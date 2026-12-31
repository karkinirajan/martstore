"""The back office: settings, team, domain and the lists a manager keeps."""

import io
import re
from datetime import timedelta

import dns.resolver
import pytest
from django.contrib.auth.models import User
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from orders.models import Coupon, DeliveryArea
from products.models import Category, Department
from stores import services
from stores.models import CustomDomain, Invitation, Membership, Plan, Role

from .helpers import other_store, visitor


@pytest.fixture
def boss(client, owner):
    client.force_login(owner)
    return client


def test_overview_counts_only_real_orders(boss, rice):
    page = boss.get(reverse("staff_home"))
    assert page.context["today"]["n"] == 0
    assert "Set your delivery areas" in page.content.decode()


def test_settings_reject_an_unreadable_colour(boss, store):
    url = reverse("store_settings")
    data = {
        **{"name": "New Name", "city": "Lalitpur", "country": "NP", "currency": "NPR"},
        **{"time_zone": "Asia/Kathmandu", "brand_colour": "#ffff00"},
    }
    page = boss.post(url, data)
    assert "brand_colour" in page.context["form"].errors
    assert "Test Mart" in page.content.decode()
    assert boss.post(url, {**data, "brand_colour": "#1a7341"}).status_code == 302
    store.refresh_from_db()
    assert (store.name, store.brand_colour, store.slug) == ("New Name", "#1a7341", "testmart")


@pytest.mark.parametrize(
    ("kind", "size", "fine"),
    [("PNG", (9, 9), True), ("TIFF", (9, 9), False), ("PNG", (6001, 1), False)],
)
def test_logos_are_ordinary_web_pictures(boss, store, kind, size, fine):
    data = io.BytesIO()
    Image.new("RGB", size).save(data, kind)
    page = boss.post(
        reverse("store_settings"),
        {
            **{"name": "N", "city": "C", "country": "NP", "currency": "NPR"},
            **{"time_zone": "Asia/Kathmandu", "brand_colour": "#1a7341"},
            "logo": SimpleUploadedFile("logo.png", data.getvalue(), "image/png"),
        },
    )
    store.refresh_from_db()
    assert bool(store.logo) == fine == (page.status_code == 302)


def test_an_invitation_works_once(boss, store):
    boss.post(reverse("team"), {"email": "sita@example.com", "role": "manager"})
    invitation = Invitation.objects.get()
    link = store.url("join", invitation.token)
    assert mail.outbox[0].to == ["sita@example.com"] and link in mail.outbox[0].body

    sita, hari = (User.objects.create_user(name) for name in ("sita", "hari"))
    path = reverse("join", args=[invitation.token])
    assert visitor(store).get(path).status_code == 302
    joining = visitor(store, sita)
    assert joining.get(path).status_code == 200
    assert not store.members.filter(user=sita).exists()  # opening the link is not enough
    joining.post(path)
    assert store.members.get(user=sita).role == Role.MANAGER
    assert visitor(store, hari).post(path).status_code == 404


def test_an_old_or_foreign_invitation_does_not_work(store, shopper):
    old = Invitation.objects.create(store=store, email="a@example.com", role="staff")
    Invitation.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=8))
    other = Invitation.objects.create(store=other_store(), email="a@example.com", role="staff")
    client = visitor(store, shopper)
    assert client.post(reverse("join", args=[old.token])).status_code == 302
    assert client.post(reverse("join", args=[other.token])).status_code == 404
    assert not Membership.objects.filter(user=shopper).exists()


def test_nobody_is_invited_as_an_owner(boss):
    page = boss.post(reverse("team"), {"email": "x@example.com", "role": "owner"})
    assert "role" in page.context["form"].errors


def test_invitations_cannot_be_used_to_send_spam(boss, store):
    for n in range(22):
        boss.post(reverse("team"), {"email": f"s{n}@example.com", "role": "staff"})
        store.invitations.all().delete()
    assert len(mail.outbox) == 20


def test_the_last_owner_stays(boss, store, hire):
    mine = store.members.get()
    boss.post(reverse("team_remove", args=[mine.pk]))
    assert store.members.count() == 1
    second = hire(Role.OWNER, "second")
    boss.post(reverse("team_remove", args=[store.members.get(user=second).pk]))
    assert store.members.get() == mine


def test_the_team_limit_counts_invitations(boss, store):
    plan = Plan.objects.create(
        name="S", slug="s", monthly_price=100, yearly_price=100, max_team=2, custom_domain=True
    )
    store.is_complimentary, store.plan = False, plan
    store.paid_until = timezone.now() + timedelta(days=5)
    store.save()
    for name in ("a", "b"):
        boss.post(reverse("team"), {"email": f"{name}@example.com", "role": "staff"})
    assert Invitation.objects.count() == 1


class Answer:
    def __init__(self, text):
        self.strings = [text.encode()]


def test_a_domain_needs_its_dns_record(boss, store, monkeypatch):
    boss.post(reverse("domain"), {"name": "Shop.Example.com."})
    claim = store.domains.get(name="shop.example.com")
    verify = reverse("domain_verify", args=[claim.pk])
    asked = []

    def look(answer):
        def resolve(name, kind, lifetime):
            asked.append((name, kind))
            if isinstance(answer, Exception):
                raise answer
            return answer

        return resolve

    for answer in (dns.resolver.NXDOMAIN(), dns.resolver.NoNameservers(), [Answer("wrong")]):
        monkeypatch.setattr(dns.resolver, "resolve", look(answer))
        boss.post(verify)
        assert not CustomDomain.objects.get(pk=claim.pk).is_verified
    monkeypatch.setattr(dns.resolver, "resolve", look([Answer("spf"), Answer(claim.token)]))
    boss.post(verify)
    assert CustomDomain.objects.get(pk=claim.pk).is_verified
    assert set(asked) == {("_martsummit.shop.example.com", "TXT")}


def test_a_domain_serves_only_one_store(monkeypatch, store):
    first = CustomDomain.objects.create(store=store, name="shop.example.com")
    second = CustomDomain.objects.create(store=other_store(), name="shop.example.com")
    for claim, expected in ((first, None), (second, "Another store already uses this domain")):
        monkeypatch.setattr(dns.resolver, "resolve", lambda *a, c=claim, **k: [Answer(c.token)])
        problem = services.verify_domain(claim)
        assert problem is expected or problem.startswith(expected)


@pytest.mark.parametrize("name", ["martsummit.test", "x.martsummit.test", "http://a.com", "a"])
def test_bad_domains_are_refused(boss, name):
    assert boss.post(reverse("domain"), {"name": name}).context["form"].errors


def test_managers_keep_their_own_lists(client, manager, shelf):
    client.force_login(manager)
    areas = reverse("setup_add", args=["areas"])
    client.post(areas, {"name": "Patan", "fee": "80", "free_over": "", "is_active": "on"})
    area = DeliveryArea.objects.get()
    assert (area.fee, area.free_over) == (80, None)
    page = client.post(areas, {"name": "Patan", "fee": "10", "is_active": "on"})
    assert page.status_code == 200 and page.context["form"].errors  # the name is taken

    data = {"name": "Pet Food", "name_ne": "", "tagline": "t", "aisle": "9", "color": "#1a7341"}
    client.post(reverse("setup_add", args=["departments"]), data)
    assert Department.objects.get(aisle=9).slug == "pet-food"

    coupon = {"code": " tihar ", "description": "d", "kind": "flat", "value": "50"}
    client.post(
        reverse("setup_add", args=["coupons"]), {**coupon, "min_spend": "0", "is_active": "on"}
    )
    assert Coupon.objects.get().code == "TIHAR"


def test_a_category_in_use_is_not_deleted(client, manager, rice):
    client.force_login(manager)
    client.post(reverse("setup_delete", args=["categories", rice.category_id]))
    rice.refresh_from_db()
    assert rice.category is not None and Category.objects.count() == 1


def test_an_entry_link_works_once_for_its_own_store(store, owner):
    other = other_store()
    token = re.search("token=(.+)", services.entry_link(store, owner))[1]
    assert services.read_entry(other, token) is None
    assert services.read_entry(store, token + "x") is None
    client = visitor(store)
    assert client.get(f"/enter/?token={token}")["Location"] == reverse("staff_home")
    assert client.get(reverse("staff_home")).status_code == 200
    again = visitor(store).get(f"/enter/?token={token}")
    assert "/users/login/" in again["Location"]


def test_an_entry_link_stops_after_a_minute(store, owner, monkeypatch):
    token = services.entry_link(store, owner).partition("token=")[2]
    monkeypatch.setattr(services, "ENTRY_SECONDS", -1)
    assert services.read_entry(store, token) is None


def test_no_entry_link_for_someone_who_left(store, owner):
    token = services.entry_link(store, owner).partition("token=")[2]
    store.members.all().delete()
    assert services.read_entry(store, token) is None
