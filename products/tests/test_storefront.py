import json
import re

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.urls import reverse

from orders.models import Order, OrderItem
from products.models import Product, Review, WishlistItem
from products.templatetags.store import money
from stores.models import Store
from stores.scoping import use_store


def names(response):
    return [p.name for p in response.context["listing"].page]


@pytest.mark.parametrize(
    ("amount", "text"),
    [(0, "Rs. 0"), (999, "Rs. 999"), (1234567.5, "Rs. 12,34,567.50"), (-100, "Rs. -100")],
)
def test_money_uses_nepali_grouping(amount, text):
    assert money(amount) == text


@pytest.mark.parametrize(
    ("size", "price", "expected"),
    [("500 g", 60, (120, "kg")), ("5 x 75 g", 120, (320, "kg")), ("1 L", 90, None), ("M", 9, None)],
)
def test_unit_price(size, price, expected):
    assert Product(unit_size=size, price=price).unit_price == expected


@pytest.mark.parametrize(
    "name", ["index", "departments", "search", "offers", "stores", "about", "cart", "track"]
)
def test_pages_open_in_an_empty_and_a_stocked_store(client, db, name, request):
    assert client.get(reverse(name)).status_code == 200
    request.getfixturevalue("rice")
    assert client.get(reverse(name)).status_code == 200


def test_search_finds_nepali_names_and_needs_every_word(client, make_product):
    make_product("Jira Rice", brand="Hulas")
    make_product("Basmati Rice", brand="Gyan")
    search = reverse("search")
    assert len(names(client.get(search, {"q": "chamal"}))) == 2
    assert names(client.get(search, {"q": "hulas chamal"})) == ["Jira Rice"]
    assert names(client.get(search, {"q": "hulas soap"})) == []


def test_filters_and_sorting(client, make_product):
    make_product("A", brand="Hulas", price=100, mrp=150)
    make_product("B", brand="Gyan", price=300, mrp=310, quantity=0)
    make_product("C", brand="Gyan", price=200, mrp=200)
    search = reverse("search")
    assert names(client.get(search, {"brand": "gyan", "sort": "price"})) == ["C", "B"]
    assert names(client.get(search, {"min": 150, "max": 250})) == ["C"]
    assert names(client.get(search, {"offer": 1, "sort": "saving"})) == ["A", "B"]
    assert names(client.get(search, {"stock": 1, "sort": "-price"})) == ["C", "A"]


@pytest.mark.parametrize(
    "bad", ["min=abc", "min=NaN", "max=Infinity", "sort=evil", "page=999", "page=x"]
)
def test_bad_filter_values_are_ignored(client, rice, bad):
    assert names(client.get(f"{reverse('search')}?{bad}")) == ["Jira Rice"]


@pytest.mark.parametrize("change", [{"is_active": False}, {"price": 0}, {"category": None}])
def test_products_not_ready_for_sale_are_hidden(client, rice, change):
    Product.objects.filter(pk=rice.pk).update(**change)
    assert names(client.get(reverse("search"))) == []
    assert client.get(rice.get_absolute_url()).status_code == 404
    assert client.post(reverse("cart_set", args=[rice.pk])).status_code == 404


def test_product_text_cannot_break_out_of_the_structured_data(client, make_product):
    product = make_product("</script><script>alert(1)</script>")
    html = client.get(product.get_absolute_url()).content.decode()
    assert "<script>alert(1)" not in html
    data = json.loads(re.search(r'ld\+json">(.*?)</script>', html, re.S)[1])
    assert data["name"].startswith("</script>")


def test_suggestions(client, rice):
    data = client.get(reverse("suggest"), {"q": "jira"}).json()
    assert [p["name"] for p in data["products"]] == ["Jira Rice"]
    assert client.get(reverse("suggest"), {"q": "j"}).json()["products"] == []


def test_listing_query_count_does_not_grow_with_products(
    client, make_product, django_assert_max_num_queries
):
    for n in range(24):
        make_product(f"Rice {n}", brand=f"Brand{n}")
    with django_assert_max_num_queries(12):
        client.get(reverse("search"))


def test_wishlist_needs_login_and_toggles(client, rice, shopper):
    url = reverse("wishlist_toggle", args=[rice.pk])
    assert client.post(url, HTTP_ACCEPT="application/json").status_code == 401
    client.force_login(shopper)
    assert client.post(url, HTTP_ACCEPT="application/json").json()["saved"] is True
    assert "Jira Rice" in client.get(reverse("wishlist")).content.decode()
    client.post(url)
    assert not WishlistItem.objects.exists()


def test_forms_do_not_redirect_to_other_sites(client, rice):
    response = client.post(reverse("cart_set", args=[rice.pk]), {"next": "https://evil.example/"})
    assert response.url == reverse("cart")


def test_only_buyers_with_a_completed_order_can_review(client, rice, shopper):
    client.force_login(shopper)
    url = reverse("review", args=[rice.pk])
    client.post(url, {"rating": 5})
    assert not Review.objects.exists()
    order = Order.objects.create(
        user=shopper, method="pickup", date="2030-01-01", goods_total=600, total=600
    )
    OrderItem.objects.create(order=order, product=rice, name="Rice", price=600, quantity=1)
    client.post(url, {"rating": 5})
    assert not Review.objects.exists()
    Order.objects.update(status="completed")
    client.post(url, {"rating": 9})
    assert not Review.objects.exists()
    client.post(url, {"rating": 5, "comment": "Good"})
    client.post(url, {"rating": 3, "comment": "Less good"})
    assert Review.objects.get().rating == 3


def test_inventory_is_for_staff_only(client, rice, shopper, clerk):
    url = reverse("inventory")
    assert client.get(url).status_code == 302
    client.force_login(shopper)
    assert client.get(url).status_code == 302
    client.force_login(clerk)
    assert client.get(url, {"q": "SKU-Jira", "aisle": "2"}).context["product_count"] == 1
    assert client.get(url, {"aisle": "²"}).status_code == 200


def test_price_rules_on_the_product_form(client, admin_user, shelf):
    client.force_login(admin_user)
    data = {
        **{"name": "Rice", "p_sku": "R", "category": shelf.pk, "description": "d", "quantity": 1},
        **{"location": "L", "action": "N"},
    }
    url = reverse("product_add")
    for price, mrp in ((0, 0), (-5, 0), (100, 90)):
        assert client.post(url, {**data, "price": price, "mrp": mrp}).status_code == 200
    assert not Product.objects.exists()
    client.post(url, {**data, "price": 100, "mrp": 0})
    assert Product.objects.get().mrp == 100


@pytest.mark.django_db(transaction=True)
def test_products_from_the_inventory_version_survive_the_upgrade():
    executor = MigrationExecutor(connection)
    executor.migrate([("orders", None), ("products", "0002_alter_product_options")])
    try:
        old = executor.loader.project_state(
            [("products", "0002_alter_product_options"), ("users", "0002_alter_profile_image")]
        ).apps
        for _ in range(2):
            old.get_model("products", "Product").objects.create(
                p_sku="SKU 1", description="d", quantity=4, location="L", action="N"
            )
        users = old.get_model("auth", "User").objects
        users.create(username="boss", is_staff=True, is_superuser=True)
        users.create(username="clerk", is_staff=True)
        users.create(username="shopper")
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
    adopted = Store.objects.get(slug="martsummit-store")
    adopted.full_clean()  # the admin can save it, so its address is not a reserved one
    assert adopted.is_live
    assert dict(adopted.members.values_list("user__username", "role")) == {
        "boss": "owner",
        "clerk": "staff",
    }
    kept = Product.all_stores.filter(store=adopted).order_by("pk")
    assert [(p.name, p.slug, p.quantity) for p in kept] == [
        ("SKU 1", "sku-1", 4),
        ("SKU 1", "sku-1-2", 4),
    ]
    with use_store(adopted):
        assert not Product.objects.on_sale_floor().exists()
