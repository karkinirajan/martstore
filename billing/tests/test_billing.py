import io
import json
from datetime import UTC, datetime, timedelta
from http.client import IncompleteRead
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

import pytest
from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from billing import gateways, services
from billing.models import Payment
from stores.models import Invitation, Plan
from stores.tests.helpers import visitor


@pytest.fixture(autouse=True)
def keys(settings):
    settings.ESEWA_PRODUCT_CODE, settings.ESEWA_SECRET_KEY = "EPAYTEST", "secret"
    settings.KHALTI_SECRET_KEY = "khalti-secret"


@pytest.fixture
def plan():
    return Plan.objects.create(
        name="Base", slug="base", monthly_price=999, yearly_price=9990, max_products=1
    )


@pytest.fixture
def unpaid(store):
    store.is_complimentary = False
    store.save()
    return store


@pytest.fixture
def client(unpaid):
    """Without a plan the store answers on its platform address, not on its own domain."""
    return visitor(unpaid)


@pytest.fixture
def gateway(monkeypatch):
    """Stands in for both gateways' servers: give it replies, read the requests."""

    class Server:
        replies, requests = [], []

    server = Server()
    server.replies, server.requests = [], []

    def urlopen(request, timeout):
        server.requests.append(request)
        reply = server.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr(gateways, "urlopen", urlopen)
    return server


def paying(store, plan, gateway="esewa", **fields):
    return Payment.objects.create(
        store=store, plan=plan, period="month", amount=999, gateway=gateway, **fields
    )


def complete(payment, **changes):
    return {
        **{"status": "COMPLETE", "transaction_uuid": str(payment.reference)},
        **{"total_amount": 999.0, "ref_id": "0001TS9"},
    } | changes


def test_esewa_fields_are_signed(unpaid, plan):
    payment = paying(unpaid, plan)
    address, fields = gateways.esewa_form(payment, "https://a/ok", "https://a/no")
    assert address.startswith("https://rc-epay.esewa.com.np/")  # the test site until told live
    assert fields["signed_field_names"] == "total_amount,transaction_uuid,product_code"
    assert fields["signature"] == gateways.esewa_signature(
        "999", payment.reference, "EPAYTEST", "secret"
    )


def test_an_owner_pays_with_esewa(client, owner, unpaid, plan, gateway):
    client.force_login(owner)
    form = client.post(
        reverse("pay"), {"plan": "base", "period": "month", "gateway": "esewa"}
    ).content.decode()
    payment = Payment.objects.get()
    assert (payment.amount, payment.status) == (999, "started")
    assert 'name="signature"' in form and "data-send-now" in form
    assert unpaid.url("esewa_return", payment.reference) in form

    gateway.replies = [complete(payment)]
    client.get(reverse("esewa_return", args=[payment.reference]) + "?data=anything")
    asked = parse_qs(urlsplit(gateway.requests[0].full_url).query)
    assert asked == {
        "product_code": ["EPAYTEST"],
        "total_amount": ["999"],
        "transaction_uuid": [str(payment.reference)],
    }
    unpaid.refresh_from_db()
    payment.refresh_from_db()
    assert unpaid.is_live and unpaid.plan == plan
    assert (payment.status, payment.transaction_id) == ("paid", "0001TS9")
    assert payment.covers_until == unpaid.paid_until


def test_an_owner_pays_with_khalti(client, owner, unpaid, plan, gateway):
    client.force_login(owner)
    gateway.replies = [{"pidx": "abc", "payment_url": "https://test-pay.khalti.com/?pidx=abc"}]
    sent = client.post(reverse("pay"), {"plan": "base", "period": "year", "gateway": "khalti"})
    assert sent["Location"] == "https://test-pay.khalti.com/?pidx=abc"
    body = json.loads(gateway.requests[0].data)
    assert body["amount"] == 999_000  # paisa
    assert gateway.requests[0].headers["Authorization"] == "Key khalti-secret"

    gateway.replies = [{"status": "Completed", "total_amount": 999_000, "transaction_id": "T1"}]
    client.get(reverse("khalti_return") + "?pidx=abc&status=Completed")
    unpaid.refresh_from_db()
    assert unpaid.is_live and unpaid.paid_until > timezone.now() + timedelta(days=360)


def test_the_browser_is_never_believed(client, unpaid, plan, gateway):
    payment = paying(unpaid, plan, "khalti", gateway_id="abc")
    gateway.replies = [{"status": "Pending", "total_amount": 99_900}]
    page = client.get(reverse("khalti_return") + "?pidx=abc&status=Completed&amount=99900")
    assert "being checked" in page.content.decode()
    payment.refresh_from_db()
    unpaid.refresh_from_db()
    assert payment.status == "started" and not unpaid.is_live


@pytest.mark.parametrize(
    "changes", [{"total_amount": 9.0}, {"transaction_uuid": "other"}, {"total_amount": None}]
)
def test_an_answer_about_another_payment_is_refused(unpaid, plan, gateway, changes):
    payment = paying(unpaid, plan)
    gateway.replies = [complete(payment, **changes)]
    with pytest.raises(gateways.GatewayError):
        services.settle(payment)
    payment.refresh_from_db()
    assert payment.status == "started"


def test_a_khalti_amount_must_match(unpaid, plan, gateway):
    payment = paying(unpaid, plan, "khalti", gateway_id="abc")
    gateway.replies = [{"status": "Completed", "total_amount": 100}]
    with pytest.raises(gateways.GatewayError):
        services.settle(payment)


def test_confirming_twice_gives_one_month(unpaid, plan):
    payment = paying(unpaid, plan)
    first = services.confirm(payment, "A").covers_until
    services.confirm(payment, "B")
    unpaid.refresh_from_db()
    payment.refresh_from_db()
    assert unpaid.paid_until == first and payment.transaction_id == "A"


def test_paying_early_adds_and_paying_late_starts_today(unpaid, plan):
    now = timezone.now()
    for left, base in ((timedelta(days=10), now + timedelta(days=10)), (timedelta(days=-9), now)):
        unpaid.paid_until = now + left
        unpaid.save()
        ends = services.confirm(paying(unpaid, plan)).covers_until
        assert abs(ends - services.add_months(base, 1)) < timedelta(minutes=1)


@pytest.mark.parametrize(("old", "new", "days"), [(999, 5994, 50), (5994, 999, 1800)])
def test_time_left_on_another_plan_counts_at_its_price(unpaid, plan, old, new, days):
    before = Plan.objects.create(name="Old", slug="old", monthly_price=old, yearly_price=old * 10)
    after = Plan.objects.create(name="New", slug="new", monthly_price=new, yearly_price=new * 10)
    now = timezone.now()
    unpaid.plan, unpaid.paid_until = before, now + timedelta(days=300)
    unpaid.save()
    ends = services.confirm(paying(unpaid, after)).covers_until
    expected = services.add_months(now + timedelta(days=days), 1)
    assert abs(ends - expected) < timedelta(minutes=1)


def test_months_end_on_a_real_day():
    assert services.add_months(datetime(2027, 1, 31, tzinfo=UTC), 1).day == 28
    assert services.add_months(datetime(2028, 2, 29, tzinfo=UTC), 12).day == 28
    assert services.add_months(datetime(2027, 12, 5, tzinfo=UTC), 1).month == 1


def http_error(code, body):
    return HTTPError("https://x", code, "", {}, io.BytesIO(json.dumps(body).encode()))


def test_a_cancelled_payment(unpaid, plan, gateway):
    payment = paying(unpaid, plan, "khalti", gateway_id="abc")
    gateway.replies = [http_error(400, {"status": "User canceled"})]
    assert services.settle(payment).status == "failed"


@pytest.mark.parametrize(
    "problem",
    [URLError("down"), TimeoutError(), IncompleteRead(b"{"), http_error(503, {}), []],
)
def test_a_gateway_that_is_down_changes_nothing(client, unpaid, plan, gateway, problem):
    payment = paying(unpaid, plan)
    gateway.replies = [problem]
    page = client.get(reverse("esewa_return", args=[payment.reference]))
    assert page.status_code == 200 and "being checked" in page.content.decode()
    payment.refresh_from_db()
    assert payment.status == "started"


def test_a_plan_must_fit(client, owner, unpaid, plan, make_product):
    make_product(name="A")
    make_product(name="B")
    client.force_login(owner)
    data = {"plan": "base", "period": "month", "gateway": "esewa"}
    reply = client.post(reverse("pay"), data, follow=True)
    assert "allows 1" in reply.content.decode()
    assert not Payment.objects.exists()


def test_people_invited_count_towards_the_plan(unpaid, plan, owner):
    plan.max_team = 2
    services.check_fits(unpaid, plan)
    for name in ("a", "b"):
        Invitation.objects.create(store=unpaid, email=f"{name}@example.com", role="staff")
    with pytest.raises(services.PlanTooSmall, match="3 people"):
        services.check_fits(unpaid, plan)


def test_a_reminder_is_sent_again_when_the_mail_server_was_down(unpaid, owner, monkeypatch):
    unpaid.paid_until = timezone.now() + timedelta(days=2)
    unpaid.save()
    with monkeypatch.context() as broken:
        broken.setattr(services, "send", lambda *a, **k: False)
        assert services.send_reminders() == 0
    assert services.send_reminders() == 1
    assert services.send_reminders() == 0


def test_only_offered_choices_are_taken(client, owner, unpaid, plan, settings):
    client.force_login(owner)
    good = {"plan": "base", "period": "month", "gateway": "esewa"}
    for bad in ({"period": "decade"}, {"gateway": "manual"}, {"gateway": ""}):
        client.post(reverse("pay"), good | bad)
    settings.ESEWA_SECRET_KEY = ""
    client.post(reverse("pay"), good)
    assert client.post(reverse("pay"), good | {"plan": "none"}).status_code == 404
    assert not Payment.objects.exists()


def test_managers_cannot_pay_or_see_billing(client, manager, unpaid, plan):
    client.force_login(manager)
    data = {"plan": "base", "period": "month", "gateway": "esewa"}
    assert client.post(reverse("pay"), data).status_code == 302
    assert not Payment.objects.exists()


def test_a_payment_page_belongs_to_its_store(unpaid, plan):
    from stores.tests.helpers import other_store

    payment = paying(unpaid, plan)
    path = reverse("esewa_return", args=[payment.reference])
    assert visitor(other_store()).get(path).status_code == 404


def test_the_hourly_job(unpaid, plan, owner, gateway, django_capture_on_commit_callbacks):
    payment = paying(unpaid, plan)
    fresh = paying(unpaid, plan)
    waiting = paying(unpaid, plan)
    now = timezone.now()
    for row, age in ((payment, timedelta(hours=1)), (waiting, timedelta(minutes=30))):
        Payment.objects.filter(pk=row.pk).update(created_at=now - age)
    # The newest is asked about first; an unpaid one stays open while the owner may be paying.
    gateway.replies = [{"status": "NOT_FOUND"}, complete(payment)]
    with django_capture_on_commit_callbacks(execute=True):
        call_command("run_billing", verbosity=0)
    status = dict(Payment.objects.values_list("pk", "status"))
    assert status == {payment.pk: "paid", fresh.pk: "started", waiting.pk: "started"}
    assert [m.subject for m in mail.outbox] == ["MartSummit: Payment received"]
    assert "Rs. 999" in mail.outbox[0].body

    unpaid.refresh_from_db()
    unpaid.paid_until = now + timedelta(days=2)
    unpaid.save()
    gateway.replies = [{"status": "PENDING"}] * 2
    call_command("run_billing", verbosity=0)
    call_command("run_billing", verbosity=0)
    assert [m.subject for m in mail.outbox][1:] == ["MartSummit: Your plan ends soon"]


def test_plan_prices_stay_in_rupees_for_a_store_abroad(client, owner, unpaid, plan):
    unpaid.currency = "USD"
    unpaid.save()
    client.force_login(owner)
    page = client.get(reverse("billing")).content.decode()
    assert "Rs. 999" in page and "$999" not in page
