from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from stores.models import CustomDomain, Plan

from .helpers import Visitor, log_in_from_shop, other_store, visitor


@pytest.fixture
def small_plan():
    return Plan.objects.create(name="Small", slug="small", monthly_price=100, yearly_price=1000)


def at(host, path="/", **extra):
    return Visitor(host).get(path, **extra)


def test_the_host_chooses_the_site():
    shop = other_store()
    assert "Put your mart online" in at("martsummit.test").content.decode()
    assert shop.name in at("othermart.martsummit.test").content.decode()
    assert shop.name in at("OtherMart.MartSummit.test:8000").content.decode()
    for host in ("nobody.martsummit.test", "evil.example", "a.othermart.martsummit.test"):
        assert at(host).status_code == 404, host


def test_www_goes_to_the_plain_domain():
    reply = at("www.martsummit.test", "/pricing/?a=1")
    assert (reply.status_code, reply["Location"]) == (301, "http://martsummit.test/pricing/?a=1")


def test_a_verified_domain_replaces_the_platform_address():
    shop = other_store()
    claim = CustomDomain.objects.create(store=shop, name="shop.example.com")
    assert at("shop.example.com").status_code == 404
    assert at("othermart.martsummit.test").status_code == 200

    CustomDomain.objects.filter(pk=claim.pk).update(verified_at=timezone.now())
    assert at("shop.example.com").status_code == 200
    moved = at("othermart.martsummit.test", "/about/?a=1")
    assert (moved.status_code, moved["Location"]) == (301, "http://shop.example.com/about/?a=1")


def test_accounts_and_the_office_stay_on_the_platforms_address(clerk, shopper, rice, store):
    CustomDomain.objects.create(store=store, name="shop.example.com", verified_at=timezone.now())
    office = "http://testmart.martsummit.test"
    for path in ("/staff/", "/inventory/", "/users/login/?next=/checkout/", "/users/register/"):
        moved = at("shop.example.com", path)
        assert moved.status_code == 302 and moved["Location"].startswith(office + path), path
    # A form sent to the store's own domain is not read there.
    data = {"username": "asha", "password": "pw-12345-xyz"}
    sent = visitor(store).post("/users/login/", data)
    assert sent.status_code == 302 and "sessionid" not in sent.cookies

    team = Visitor("testmart.martsummit.test")
    team.force_login(clerk)
    for path in ("/", "/staff/", rice.get_absolute_url()):
        assert team.get(path).status_code == 200, path  # works even if the domain is broken
    # What the login page itself loads is not sent to another site.
    for path in ("/shop/suggest/?q=rice", "/site.webmanifest"):
        assert at("testmart.martsummit.test", path).status_code == 200, path
    assert store.url("staff_orders") == f"{office}/staff/orders/"
    assert store.url("track") == "http://shop.example.com/orders/track/"


def test_a_shopper_comes_back_to_the_stores_domain_logged_in(shopper, rice, store):
    CustomDomain.objects.create(store=store, name="shop.example.com", verified_at=timezone.now())
    shop = visitor(store)
    shop.post(f"/cart/{rice.pk}/", {"quantity": "+1"})
    link = log_in_from_shop(shop, store, "asha")
    office = Visitor(store.platform_host)
    page = office.get("/users/login/")
    assert "http://shop.example.com" in page["Content-Security-Policy"].partition("form-action")[2]
    assert office.get(link)["Location"] == "/users/login/"  # good on the other address only
    assert shop.get(link)["Location"] == "/orders/"
    assert shop.get("/orders/").status_code == 200
    assert rice.name in shop.get("/cart/").content.decode()
    assert "/users/login/" in shop.get(link)["Location"]


def test_nobody_can_log_others_in_to_their_own_account(shopper, store):
    CustomDomain.objects.create(store=store, name="shop.example.com", verified_at=timezone.now())
    link = log_in_from_shop(visitor(store), store, "asha")
    victim = visitor(store)
    assert "/users/login/" in victim.get(link)["Location"]
    victim.get("/users/login/")  # has a mark, but not the same one
    assert "/users/login/" in victim.get(link)["Location"]
    assert victim.get("/orders/").status_code == 302

    # Without a mark there is no link, and the login starts again at the store's domain.
    data = {"username": "asha", "password": "pw-12345-xyz"}
    reply = Visitor(store.platform_host).post("/users/login/?next=/orders/", data)
    assert reply["Location"] == "http://shop.example.com/users/login/?next=%2Forders%2F"


def test_a_mark_lasts_while_someone_signs_up(shopper, store):
    CustomDomain.objects.create(store=store, name="shop.example.com", verified_at=timezone.now())
    shop, office = visitor(store), Visitor(store.platform_host)
    office.get(shop.get("/users/register/")["Location"].partition(".test")[2])
    data = {"username": "asha", "password": "pw-12345-xyz"}
    link = office.post("/users/login/", data)["Location"]
    assert shop.get(link.partition(".com")[2])["Location"] == "/"


def test_a_session_without_a_place_is_refused(clerk, store):
    old = Client(headers={"host": store.host})
    old.force_login(clerk)
    assert old.get("/staff/").status_code == 302


def test_a_domain_is_not_used_on_a_plan_without_it(small_plan):
    shop = other_store(
        is_complimentary=False, plan=small_plan, paid_until=timezone.now() + timedelta(days=9)
    )
    CustomDomain.objects.create(store=shop, name="shop.example.com", verified_at=timezone.now())
    assert shop.host == "othermart.martsummit.test"
    assert at("shop.example.com")["Location"] == "http://othermart.martsummit.test/"


def test_a_store_opens_when_it_is_paid_for(hire, small_plan):
    from stores.models import Role

    shop = other_store(is_complimentary=False)
    owner = hire(Role.OWNER, shop=shop)
    closed = visitor(shop).get("/")
    assert closed.status_code == 503 and closed["X-Robots-Tag"] == "noindex"
    assert "Disallow: /\n" in visitor(shop).get("/robots.txt").content.decode()
    assert visitor(shop).get("/users/login/").status_code == 200
    assert visitor(shop, owner).get("/").status_code == 200

    now = timezone.now()
    for paid_until, status in (
        (now + timedelta(days=1), 200),
        (now - timedelta(days=2), 200),  # the days of grace
        (now - timedelta(days=4), 503),
    ):
        shop.paid_until = paid_until
        shop.save()
        assert visitor(shop).get("/").status_code == status
    shop.is_complimentary = shop.is_suspended = True
    shop.save()
    assert visitor(shop).get("/").status_code == 503


def test_caddy_gets_certificates_for_known_names_only():
    other_store()
    for domain, status in (
        ("martsummit.test", 200),
        ("www.martsummit.test", 200),
        ("othermart.martsummit.test", 200),
        ("testmart.martsummit.test", 200),
        ("nobody.martsummit.test", 404),
        ("evil.example", 404),
        ("", 404),
    ):
        reply = at("10.0.0.5:8000", "/internal/tls-check", query_params={"domain": domain})
        assert reply.status_code == status, domain
    assert at("10.0.0.5:8000", "/internal/healthz").content == b"ok"


def test_admin_is_for_superusers_on_the_platform_only(platform, admin_user, owner, client):
    client.force_login(admin_user)
    assert client.get("/admin/").status_code == 404
    platform.force_login(owner)
    assert platform.get("/admin/").status_code == 302
    platform.force_login(admin_user)
    for page in ("", "stores/store/", "stores/store/add/", "stores/plan/", "billing/payment/"):
        assert platform.get(f"/admin/{page}").status_code == 200, page
    for page in ("billing/payment/add/", "products/product/", "orders/order/", "orders/coupon/"):
        assert platform.get(f"/admin/{page}").status_code == 200, page
    assert platform.get("/admin/platform_site/enquiry/").status_code == 200


def test_security_headers(client, store, settings):
    policy = client.get("/")["Content-Security-Policy"]
    assert "script-src 'self';" in policy and "frame-ancestors 'none'" in policy
    settings.SECURE_HSTS_SECONDS = 100
    CustomDomain.objects.create(store=store, name="shop.example.com", verified_at=timezone.now())
    secure = visitor(store).get("/", secure=True)
    assert "includeSubDomains" not in secure["Strict-Transport-Security"]
