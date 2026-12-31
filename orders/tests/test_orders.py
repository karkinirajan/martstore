from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from django.utils import timezone

from orders import services
from orders.cart import MAX_PER_LINE, Cart
from orders.forms import CheckoutForm, clean_phone_number
from orders.models import Coupon, Order, PointsEntry


def tomorrow():
    return (timezone.localdate() + timedelta(days=1)).isoformat()


@pytest.fixture
def details(kathmandu):
    return {
        "method": "delivery",
        "name": "Asha",
        "phone": "9800000000",
        "area": kathmandu.pk,
        "address": "Tole 1",
        "date": tomorrow(),
        "slot": "morning",
        "payment": "cash",
    }


def put(client, product, quantity):
    return client.post(
        reverse("cart_set", args=[product.pk]),
        {"quantity": quantity},
        HTTP_ACCEPT="application/json",
    ).json()


def buy(client, details, **changes):
    goods = client.get(reverse("cart")).context["quote"].goods_total
    return client.post(reverse("checkout"), {**details, "expected_goods_total": goods, **changes})


# Cart


def test_cart_quantities(client, rice):
    assert put(client, rice, "+1")["quantity"] == 1
    assert put(client, rice, "+1")["count"] == 2
    assert put(client, rice, "5")["total"] == "Rs. 3,000"
    assert put(client, rice, "-1")["quantity"] == 4
    assert put(client, rice, "junk")["quantity"] == 4
    assert put(client, rice, "0")["count"] == 0


def test_cart_never_holds_more_than_the_stock_or_the_limit(client, make_product):
    few, many = make_product("Few", quantity=3), make_product("Many", quantity=500)
    assert put(client, few, "10") | {"message": ""} == {
        **{"quantity": 3, "count": 3, "total": "Rs. 1,800", "limited": True, "message": ""}
    }
    assert put(client, many, "100")["quantity"] == MAX_PER_LINE


def test_cart_drops_products_taken_off_sale(client, rice):
    put(client, rice, "2")
    rice.is_active = False
    rice.save()
    assert client.get(reverse("cart")).context["cart"].count == 0


# Pricing


@pytest.mark.parametrize(("goods", "fee"), [(1999, 100), (2000, 0)])
def test_delivery_is_free_from_the_threshold(kathmandu, goods, fee):
    assert services.quote(Decimal(goods), area=kathmandu).delivery_fee == fee


def test_percent_coupon_is_capped_and_needs_the_minimum(db):
    Coupon.objects.create(code="ten", kind="percent", value=10, min_spend=1000, max_discount=300)
    assert services.quote(Decimal(999), "TEN").coupon_discount == 0
    assert services.quote(Decimal(1555), "TEN").coupon_discount == 155
    assert services.quote(Decimal(9000), "TEN").coupon_discount == 300


def test_coupon_outside_its_dates_is_refused(db):
    now = timezone.now()
    Coupon.objects.create(code="OLD", kind="flat", value=50, ends_at=now - timedelta(hours=1))
    Coupon.objects.create(code="SOON", kind="flat", value=50, starts_at=now + timedelta(hours=1))
    assert services.find_coupon("old", Decimal(500))[0] is None
    assert services.find_coupon("soon", Decimal(500))[0] is None


def test_points_never_pay_for_delivery(kathmandu):
    price = services.quote(Decimal(500), points_balance=9999, area=kathmandu)
    assert (price.points_used, price.total) == (500, 100)


# Checkout


def test_guest_order_takes_stock_and_is_private(client, rice, details, django_user_model):
    put(client, rice, "2")
    response = buy(client, details)
    order = Order.objects.get()
    assert response.url == order.get_absolute_url()
    assert (order.goods_total, order.delivery_fee, order.total) == (1200, 100, 1300)
    rice.refresh_from_db()
    assert rice.quantity == 48 and order.number in rice.action
    assert client.get(reverse("cart")).context["cart"].count == 0
    assert client.get(order.get_absolute_url()).status_code == 200

    client.session.flush()
    client.cookies.clear()
    assert client.get(order.get_absolute_url()).status_code == 404
    client.force_login(django_user_model.objects.create_user("nosy", password="x"))
    assert client.get(order.get_absolute_url()).status_code == 404
    assert client.post(reverse("order_cancel", args=[order.number])).status_code == 404


def test_tracking_needs_the_matching_phone(client, rice, details):
    put(client, rice, "1")
    buy(client, details)
    order = Order.objects.get()
    client.cookies.clear()
    track = reverse("track")
    wrong = client.post(track, {"number": order.number, "phone": "9811111111"})
    assert wrong.status_code == 200
    assert client.get(order.get_absolute_url()).status_code == 404
    right = client.post(track, {"number": order.number.lower(), "phone": "+977-9800000000"})
    assert right.url == order.get_absolute_url()
    assert client.get(right.url).status_code == 200


def test_order_is_refused_when_stock_ran_out(client, rice, make_product, details):
    dal = make_product("Dal")
    put(client, dal, "1")
    put(client, rice, "5")
    checkout_goods = client.get(reverse("checkout")).context["quote"].goods_total
    cart = Cart(client.session)
    assert cart.lines  # read before the stock changes, as a slow shopper would
    rice.quantity = 4
    rice.save()
    order = Order(method="pickup", date=tomorrow(), slot="morning", payment="cash")
    with pytest.raises(services.CheckoutError, match="only 4 left"):
        services.place_order(cart, order, expected_goods_total=checkout_goods)
    dal.refresh_from_db()
    assert not Order.objects.exists() and dal.quantity == 50


def test_order_is_refused_when_a_price_changed(client, rice, details):
    put(client, rice, "1")
    old_total = client.get(reverse("checkout")).context["quote"].goods_total
    rice.price = 650
    rice.save()
    response = buy(client, details, expected_goods_total=old_total)
    assert response.url == reverse("cart") and not Order.objects.exists()


def test_old_bills_keep_their_price(client, rice, details):
    put(client, rice, "1")
    buy(client, details)
    rice.price = 999
    rice.save()
    assert Order.objects.get().items.get().price == 600


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"area": ""}, "area"),
        ({"address": ""}, "address"),
        ({"phone": "12345"}, "phone"),
        ({"method": "pickup"}, "branch"),
        ({"date": "2020-01-01"}, "date"),
        ({"date": "2099-01-01"}, "date"),
        ({"payment": "barter"}, "payment"),
    ],
)
def test_checkout_problems_are_shown_beside_the_field(client, rice, details, changes, field):
    put(client, rice, "1")
    response = buy(client, details, **changes)
    assert field in response.context["form"].errors and not Order.objects.exists()


def test_pickup_has_no_fee_or_address(client, rice, details, branch):
    put(client, rice, "1")
    buy(client, details, method="pickup", branch=branch.pk)
    order = Order.objects.get()
    assert (order.total, order.area, order.address, order.branch) == (600, None, "", branch)


def test_a_slot_that_has_started_cannot_be_booked(details, monkeypatch):
    noon = datetime(2027, 1, 5, 12, 30, tzinfo=ZoneInfo("Asia/Kathmandu"))
    monkeypatch.setattr(timezone, "now", lambda: noon)
    form = {**details, "date": "2027-01-05", "expected_goods_total": 1}
    assert "slot" in CheckoutForm({**form, "slot": "afternoon"}).errors
    assert "slot" not in CheckoutForm({**form, "slot": "evening"}).errors


@pytest.mark.parametrize("text", ["9800000000", "+977 980-0000000", "9779800000000"])
def test_phone_numbers_are_normalised(text):
    assert clean_phone_number(text) == "9800000000"


# After the order


def finish(order):
    while order.next_status:
        assert services.advance(order, order.next_status)


def test_points_are_earned_spent_and_returned(client, rice, details, shopper):
    client.force_login(shopper)
    put(client, rice, "5")
    buy(client, details)
    first = Order.objects.get()
    assert PointsEntry.balance_of(shopper) == 0
    finish(first)
    assert PointsEntry.balance_of(shopper) == 30

    put(client, rice, "1")
    buy(client, details, use_points="on")
    second = Order.objects.first()
    assert (second.points_used, second.total) == (30, 670)
    assert PointsEntry.balance_of(shopper) == 0
    assert services.cancel(second)
    assert PointsEntry.balance_of(shopper) == 30


def test_cancelling_twice_returns_stock_once(client, rice, details):
    put(client, rice, "3")
    buy(client, details)
    order, stale = Order.objects.get(), Order.objects.get()
    assert services.cancel(order)
    assert not services.cancel(stale)
    rice.refresh_from_db()
    assert rice.quantity == 50


def test_completing_twice_earns_points_once(client, rice, details, shopper):
    client.force_login(shopper)
    put(client, rice, "5")
    buy(client, details)
    Order.objects.update(status="on_the_way")
    order, stale = Order.objects.get(), Order.objects.get()
    assert services.advance(order, "completed")
    assert not services.advance(stale, "completed")
    assert PointsEntry.balance_of(shopper) == 30


def test_customer_cannot_cancel_a_packed_order_but_staff_can(client, rice, details, clerk):
    put(client, rice, "1")
    buy(client, details)
    Order.objects.update(status="packed")
    order = Order.objects.get()
    client.post(reverse("order_cancel", args=[order.number]))
    order.refresh_from_db()
    assert order.status == "packed"
    client.force_login(clerk)
    client.post(reverse("staff_order_move", args=[order.number]), {"status": "cancelled"})
    order.refresh_from_db()
    assert order.status == "cancelled"


def test_staff_move_orders_one_step_at_a_time(client, rice, details, clerk, shopper):
    put(client, rice, "1")
    buy(client, details)
    order = Order.objects.get()
    url = reverse("staff_order_move", args=[order.number])
    client.force_login(shopper)
    client.post(url, {"status": "confirmed"})
    order.refresh_from_db()
    assert order.status == "placed"
    client.force_login(clerk)
    for status in ("completed", "nonsense", "confirmed"):
        client.post(url, {"status": status})
    order.refresh_from_db()
    assert order.status == "confirmed"
    assert client.get(reverse("staff_orders"), {"status": "confirmed"}).status_code == 200


def test_buy_again_skips_what_is_gone(client, rice, make_product, details, shopper):
    client.force_login(shopper)
    dal = make_product("Dal")
    put(client, rice, "2")
    put(client, dal, "1")
    buy(client, details)
    dal.delete()
    client.post(reverse("order_again", args=[Order.objects.get().number]))
    assert client.get(reverse("cart")).context["cart"].count == 2
    assert client.get(reverse("my_orders")).status_code == 200


def test_admin_cannot_edit_order_money(platform, admin_user, rice, client, details):
    put(client, rice, "1")
    buy(client, details)
    order = Order.objects.get()
    url = f"/admin/orders/order/{order.pk}/change/"
    assert client.get(url).status_code == 404  # only on the platform's own site
    platform.force_login(admin_user)
    page = platform.get(url)
    assert page.status_code == 200
    assert 'name="total"' not in page.content.decode()
