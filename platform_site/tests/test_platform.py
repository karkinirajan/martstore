import re

import pytest
from django.contrib.auth.models import User
from django.core import mail
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from orders.models import Branch
from platform_site.models import Enquiry
from products.models import Category, Department
from stores.models import Plan, Store
from stores.scoping import use_store

NEW_STORE = {"name": "Himal Mart", "slug": "himal-mart", "country": "NP", "city": "Pokhara"}
NEW_OWNER = {
    **{"username": "himal", "email": "himal@example.com"},
    **{"password1": "pw-12345-xyz", "password2": "pw-12345-xyz"},
}


def test_pages_show_the_plans(platform):
    call_command("seed_plans", verbosity=0)
    call_command("seed_plans", verbosity=0)
    assert Plan.objects.count() == 3
    page = platform.get("/pricing/").content.decode()
    for plan in Plan.objects.all():
        assert plan.name in page


def test_opening_a_store_from_nothing(platform):
    reply = platform.post("/start/", NEW_STORE | NEW_OWNER)
    store = Store.objects.get(slug="himal-mart")
    assert (store.currency, store.time_zone, store.is_live) == ("NPR", "Asia/Kathmandu", False)
    assert store.email == "himal@example.com"
    assert store.members.get().user.username == "himal" and store.members.get().role == "owner"
    with use_store(store):
        assert (Department.objects.count(), Branch.objects.count()) == (18, 1)
        assert Category.objects.exists()

    link = reply["Location"]
    assert link.startswith("http://himal-mart.martsummit.test/enter/?token=")
    inside = Client(headers={"host": "himal-mart.martsummit.test"})
    home = inside.get(link.partition(".test")[2], follow=True)
    assert home.status_code == 200 and "Himal Mart today" in home.content.decode()
    assert "Customers cannot see this store yet" in home.content.decode()


def test_a_store_abroad_uses_its_own_money(platform, shopper):
    platform.force_login(shopper)
    platform.post("/start/", NEW_STORE | {"country": "AU", "city": "Sydney"})
    store = Store.objects.get(slug="himal-mart")
    assert (store.currency, store.time_zone) == ("AUD", "Australia/Sydney")
    assert store.members.get().user == shopper


def test_a_wrong_form_creates_nothing(platform):
    for bad in ({"slug": "testmart"}, {"slug": "admin"}, {"slug": "a b"}, {"password2": "x"}):
        page = platform.post("/start/", NEW_STORE | NEW_OWNER | bad)
        assert page.status_code == 200, bad
    assert not User.objects.exists() and Store.objects.count() == 1


def test_your_stores(platform, owner, store):
    assert "/users/login/" in platform.get("/my-stores/")["Location"]
    platform.force_login(owner)
    page = platform.get("/my-stores/").content.decode()
    assert "Test Mart" in page
    path = re.search(r"/my-stores/testmart/", page)[0]
    assert platform.get(path)["Location"].startswith(
        "http://testmart.martsummit.test/enter/?token="
    )
    Store.objects.create(name="X", slug="notmine", city="C")
    assert platform.get("/my-stores/notmine/").status_code == 404


def test_logging_in_leads_to_your_stores(platform, owner):
    data = {"username": "owner", "password": "pw-12345-xyz"}
    assert platform.post("/users/login/", data)["Location"] == "/my-stores/"
    assert platform.get("/users/profile/").status_code == 200
    assert platform.get("/users/register/")["Location"] == "/start/"


@pytest.mark.parametrize("site", ["client", "platform"])
def test_too_many_wrong_passwords(request, site, owner):
    browser = request.getfixturevalue(site)
    wrong = {"username": "owner", "password": "wrong"}
    codes = [browser.post("/users/login/", wrong).status_code for _ in range(9)]
    assert codes == [200] * 8 + [429]
    right = {"username": "owner", "password": "pw-12345-xyz"}
    assert browser.post("/users/login/", right).status_code == 429
    elsewhere = browser.post(
        "/users/login/", right, headers={"x-forwarded-for": "1.1.1.1, 9.9.9.9"}
    )
    assert elsewhere.status_code == 302


def test_a_message_is_kept_and_sent(platform, settings):
    settings.MARTSUMMIT_SUPPORT_EMAIL = "help@martsummit.test"
    data = {"name": "Asha", "email": "asha@example.com", "message": "<b>Hello</b>"}
    platform.post("/contact/", data)
    assert Enquiry.objects.get().name == "Asha"
    assert mail.outbox[0].reply_to == ["asha@example.com"]
    assert "&lt;b&gt;" in mail.outbox[0].alternatives[0][0]
    platform.post("/contact/", data | {"website": "http://spam"})
    assert Enquiry.objects.count() == 1


def test_password_reset_works_on_the_platform(platform, owner):
    platform.post(reverse("password_reset"), {"email": owner.email})
    assert "http://martsummit.test/users/" in mail.outbox[0].body


def test_the_demonstration_store():
    call_command("seed_store", store="demo-mart", name="Demo Mart", verbosity=0)
    demo = Store.objects.get(slug="demo-mart")
    page = Client(headers={"host": demo.host}).get("/")
    assert page.status_code == 200 and "Demo Mart" in page.content.decode()
