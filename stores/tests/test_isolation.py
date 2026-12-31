"""One store must never see, sell or change another store's rows."""

import pytest
from django.apps import apps
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.urls import reverse

from orders.models import Branch, Coupon, Order, PointsEntry
from products.models import Product, WishlistItem
from stores.models import Role
from stores.scoping import NoStoreSelected, StoreOwned, use_store

from .helpers import other_store, stock, visitor


@pytest.fixture
def other():
    return other_store()


def test_the_default_manager_sees_one_store_and_nothing_without_one(other, rice):
    foreign = stock(other)
    assert list(Product.objects.all()) == [rice]
    with use_store(other):
        assert list(Product.objects.all()) == [foreign]
    with use_store(None):
        assert not Product.objects.exists()
        with pytest.raises(NoStoreSelected):
            Product.objects.create(p_sku="X", description="d", quantity=1, location="L", action="N")
        with pytest.raises(NoStoreSelected):
            Branch.objects.bulk_create([Branch(name="B", address="A", city="C")])
    assert Product.all_stores.count() == 2


def test_every_model_that_belongs_to_a_store_is_scoped():
    owned = {m.__name__ for m in apps.get_models() if issubclass(m, StoreOwned)}
    assert owned == {
        *("Department", "Category", "Brand", "Product"),
        *("Branch", "DeliveryArea", "Coupon", "Order", "PointsEntry"),
    }


def test_related_lists_stay_in_the_store(other, rice):
    foreign = stock(other)
    assert foreign.category.products.count() == 0  # read while the first store is current
    with use_store(other):
        assert foreign.category.products.count() == 1


def test_two_stores_can_use_the_same_names(other, rice):
    twin = stock(other, name=rice.name, unit_size=rice.unit_size, p_sku=rice.p_sku)
    assert (twin.slug, twin.p_sku) == (rice.slug, rice.p_sku)
    Coupon.objects.create(code="DASHAIN", description="d", kind="flat", value=10)
    with use_store(other):
        Coupon.objects.create(code="DASHAIN", description="d", kind="flat", value=90)
        with pytest.raises(IntegrityError), transaction.atomic():
            Coupon.objects.create(code="DASHAIN", description="d", kind="flat", value=5)


def test_pages_do_not_show_another_stores_goods(client, other, rice):
    foreign = stock(other, name="Secret Rice")
    for url in ("/", "/shop/?q=rice", "/shop/suggest/?q=rice", "/sitemap-products.xml"):
        page = client.get(url)
        text = page.content.decode()
        assert page.status_code == 200 and "Secret" not in text and "secret-rice" not in text, url
    assert client.get(foreign.get_absolute_url()).status_code == 404
    assert "Secret Rice" in visitor(other).get(foreign.get_absolute_url()).content.decode()


def test_a_cart_cannot_hold_another_stores_product(client, other):
    foreign = stock(other)
    reply = client.post(reverse("cart_set", args=[foreign.pk]), {"quantity": "+1"})
    assert reply.status_code == 404
    client.post(reverse("wishlist_toggle", args=[foreign.pk]))
    assert not WishlistItem.objects.exists()


def test_a_manager_cannot_reach_another_stores_rows(client, other, manager):
    foreign = stock(other)
    with use_store(other):
        branch = Branch.objects.create(name="B", address="A", city="C")
    client.force_login(manager)
    assert client.get(reverse("product_edit", args=[foreign.pk])).status_code == 404
    assert client.post(reverse("product_delete", args=[foreign.pk])).status_code == 404
    assert client.get(reverse("setup_edit", args=["branches", branch.pk])).status_code == 404
    assert client.post(reverse("setup_delete", args=["branches", branch.pk])).status_code == 404
    assert Branch.all_stores.count() == 1


def test_a_form_does_not_offer_another_stores_categories(client, other, shelf, manager):
    foreign = stock(other)
    client.force_login(manager)
    data = {
        **{"name": "Rice", "p_sku": "R", "category": foreign.category_id, "description": "d"},
        **{"quantity": 1, "price": 10, "mrp": 10, "location": "L", "action": "N"},
    }
    page = client.post(reverse("product_add"), data)
    assert "category" in page.context["form"].errors
    assert not Product.objects.exists()


def test_orders_are_private_to_the_store(client, other, clerk):
    with use_store(other):
        order = Order.objects.create(
            **{"name": "Sita", "phone": "9800000000", "method": "pickup", "slot": "morning"},
            **{"date": "2030-01-01", "goods_total": 10, "total": 10},
        )
    client.force_login(clerk)
    assert "Sita" not in client.get(reverse("staff_orders")).content.decode()
    assert client.get(order.get_absolute_url()).status_code == 404
    moved = client.post(reverse("staff_order_move", args=[order.number]), {"status": "confirmed"})
    assert moved.status_code == 404
    found = client.post(reverse("track"), {"number": order.number, "phone": order.phone})
    assert found.status_code == 200 and found.context["form"].errors


def test_club_points_belong_to_one_store(other, shopper):
    PointsEntry.objects.create(user=shopper, points=50, reason="r")
    assert PointsEntry.balance_of(shopper) == 50
    with use_store(other):
        assert PointsEntry.balance_of(shopper) == 0


def test_a_role_counts_in_one_store_only(other, owner):
    elsewhere = visitor(other, owner)
    for name in ("staff_home", "staff_orders", "inventory", "store_settings", "billing"):
        reply = elsewhere.get(reverse(name))
        assert reply.status_code == 302 and "/users/login/" in reply["Location"], name


def test_a_login_at_one_store_is_not_a_login_at_another(client, other, shopper):
    client.force_login(shopper)
    # Browsers keep cookies per host; a copied cookie would still only name the same account.
    assert visitor(other).get(reverse("my_orders")).status_code == 302


@pytest.mark.parametrize(
    ("role", "allowed"),
    [
        (Role.STAFF, {"staff_home", "staff_orders", "inventory"}),
        (
            Role.MANAGER,
            {
                *("staff_home", "staff_orders", "inventory", "store_settings", "import_products"),
                *("export_products", "product_add"),
            },
        ),
    ],
)
def test_roles_open_only_their_own_pages(client, hire, role, allowed):
    client.force_login(hire(role))
    pages = {
        *("staff_home", "staff_orders", "inventory", "store_settings", "import_products"),
        *("export_products", "product_add", "team", "domain", "billing"),
    }
    opened = {name for name in pages if client.get(reverse(name)).status_code == 200}
    assert opened == allowed


def test_an_owner_opens_every_page(client, owner):
    client.force_login(owner)
    for name in ("store_settings", "team", "domain", "billing"):
        assert client.get(reverse(name)).status_code == 200, name
    for kind in ("departments", "categories", "brands", "areas", "branches", "coupons"):
        assert client.get(reverse("setup_list", args=[kind])).status_code == 200, kind
        assert client.get(reverse("setup_add", args=[kind])).status_code == 200, kind
    assert client.get(reverse("setup_list", args=["users"])).status_code == 404


def test_djangos_staff_flag_opens_nothing(client):
    client.force_login(User.objects.create_user("old", is_staff=True))
    assert client.get(reverse("staff_home")).status_code == 302
