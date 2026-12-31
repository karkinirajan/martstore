"""An account works in every store, and a store's owner controls that store's own domain.

So nothing that passes through one store's address may open the account somewhere else.
"""

import pytest
from django.contrib.auth.models import User
from django.core import mail
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from stores.models import CustomDomain
from stores.tests.helpers import other_store, visitor


@pytest.fixture
def trap(owner):
    """A store on a domain whose owner reads everything sent to it."""
    shop = other_store("trap")
    CustomDomain.objects.create(store=shop, name="trap.example.com", verified_at=timezone.now())
    return shop


def office(store):
    return Client(headers={"host": store.platform_host})


def test_reset_links_lead_to_the_platform_only(trap, owner):
    office(trap).post(reverse("password_reset"), {"email": owner.email})
    assert "http://martsummit.test/users/password-reset-confirm/" in mail.outbox[0].body
    assert "trap" not in mail.outbox[0].body


@pytest.mark.parametrize("target", ["client", "platform", "same store"])
def test_a_session_works_only_where_it_began(request, trap, owner, target):
    link = office(trap).post(
        reverse("login") + "?next=/orders/", {"username": "owner", "password": "pw-12345-xyz"}
    )["Location"]
    there = visitor(trap)
    there.get(link.partition(".com")[2])
    assert there.get(reverse("my_orders")).status_code == 200
    thief = office(trap) if target == "same store" else request.getfixturevalue(target)
    thief.cookies["sessionid"] = there.cookies["sessionid"].value
    page = thief.get("/my-stores/" if target == "platform" else reverse("profile"))
    assert page.status_code == 302 and "/users/login/" in page["Location"]
    # The copied session is ended, not only refused.
    assert there.get(reverse("my_orders")).status_code == 302


def test_a_guests_cart_stays_in_its_store(client, rice, trap):
    client.post(reverse("cart_set", args=[rice.pk]), {"quantity": "+1"})
    assert rice.name in client.get(reverse("cart")).content.decode()
    other = visitor(trap)
    other.cookies["sessionid"] = client.cookies["sessionid"].value
    assert rice.name not in other.get(reverse("cart")).content.decode()


def test_a_new_name_or_email_address_needs_the_password(client, owner):
    client.force_login(owner)
    data = {"username": "owner", "email": "thief@example.com"}
    for change in (data, {"username": "thief", "email": owner.email}):
        page = client.post(reverse("profile"), change)
        assert "current_password" in page.context["u_form"].errors
    stored = User.objects.get(pk=owner.pk)
    assert (stored.username, stored.email) == ("owner", owner.email)
    client.post(reverse("profile"), data | {"current_password": "pw-12345-xyz"})
    assert User.objects.get(pk=owner.pk).email == "thief@example.com"


def test_the_password_cannot_be_guessed_on_the_profile_page(client, owner):
    client.force_login(owner)
    data = {"username": "owner", "email": "thief@example.com"}
    for n in range(8):
        client.post(reverse("profile"), data | {"current_password": f"guess-{n}"})
    client.post(reverse("profile"), data | {"current_password": "pw-12345-xyz"})
    assert User.objects.get(pk=owner.pk).email == owner.email


def test_a_superuser_never_logs_in_on_a_stores_domain(platform, trap, admin_user):
    data = {"username": "admin", "password": "password"}
    at_the_office = office(trap).post(reverse("login"), data)
    assert "trap.example.com" not in at_the_office["Location"]
    platform.force_login(admin_user)
    link = platform.get("/my-stores/trap/")["Location"]
    assert link.startswith("http://trap.martsummit.test/enter/")
    inside = office(trap)
    assert inside.get(link.partition(".test")[2])["Location"] == reverse("staff_home")
    assert inside.get(reverse("staff_home")).status_code == 200


def test_the_admin_has_no_login_page_of_its_own(platform, admin_user):
    page = platform.get("/admin/stores/store/", follow=True)
    assert page.redirect_chain[-1][0] == "/users/login/?next=/admin/stores/store/"
    assert platform.post("/admin/login/", {"username": "a", "password": "b"}).status_code == 302
    platform.force_login(admin_user)
    assert platform.get("/admin/login/")["Location"] == "/admin/"
