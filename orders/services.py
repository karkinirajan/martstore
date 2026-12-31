"""Pricing and the order life cycle. Every stock and points movement happens here."""

from dataclasses import dataclass
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import F

from products.models import Product
from products.templatetags.store import money

from . import emails
from .models import Coupon, Order, OrderEvent, OrderItem, PointsEntry

SPEND_PER_POINT_EARNED = 100


class CheckoutError(Exception):
    """The order cannot be placed; the message is written for the customer."""


@dataclass(frozen=True)
class Quote:
    goods_total: Decimal
    coupon_code: str = ""
    coupon_discount: Decimal = Decimal(0)
    points_used: int = 0
    delivery_fee: Decimal = Decimal(0)

    @property
    def goods_due(self):
        return self.goods_total - self.coupon_discount - self.points_used

    @property
    def total(self):
        return self.goods_due + self.delivery_fee

    @property
    def points_to_earn(self):
        return int(self.goods_due // SPEND_PER_POINT_EARNED)


def find_coupon(code, goods_total):
    """Return ``(coupon, None)`` or ``(None, why it does not apply)``."""
    coupon = Coupon.running().filter(code=code.strip().upper()).first()
    if coupon is None:
        return None, "That code is not valid or has ended."
    if goods_total < coupon.min_spend:
        short = coupon.min_spend - goods_total
        return None, f"Add {money(short)} more to use {coupon.code}."
    return coupon, None


def quote(goods_total, coupon_code="", points_balance=0, area=None):
    """Price a basket. A point is worth 1 unit of the store's currency; none pay for delivery."""
    discount, used_code = Decimal(0), ""
    if coupon_code:
        coupon, _ = find_coupon(coupon_code, goods_total)
        if coupon:
            discount, used_code = coupon.discount_on(goods_total), coupon.code
    after_coupon = goods_total - discount
    return Quote(
        goods_total=goods_total,
        coupon_code=used_code,
        coupon_discount=discount,
        points_used=max(0, min(points_balance, int(after_coupon))),
        delivery_fee=area.fee_for(after_coupon) if area else Decimal(0),
    )


@transaction.atomic
def place_order(cart, order, *, user=None, use_points=False, expected_goods_total=None):
    """Turn the cart into a saved order and take the stock.

    ``order`` is an unsaved Order carrying the customer's checkout details.
    """
    wanted = {line.product.pk: line.quantity for line in cart.lines}
    if not wanted:
        raise CheckoutError("Your cart is empty.")
    # Locked in id order so two orders for the same items cannot deadlock.
    products = {
        p.pk: p
        for p in Product.objects.on_sale_floor()
        .select_for_update()
        .filter(pk__in=wanted)
        .order_by("pk")
    }
    for pk, quantity in wanted.items():
        product = products.get(pk)
        if product is None or product.quantity < quantity:
            name = product or Product.objects.filter(pk=pk).first() or "An item"
            left = product.quantity if product else 0
            raise CheckoutError(f"{name}: only {left} left. Update your cart to continue.")

    goods_total = sum((products[pk].price * qty for pk, qty in wanted.items()), Decimal(0))
    if expected_goods_total is not None and goods_total != expected_goods_total:
        raise CheckoutError("A price in your cart has changed. Check the new total and try again.")
    if cart.coupon_code:
        _, problem = find_coupon(cart.coupon_code, goods_total)
        if problem:
            raise CheckoutError(f"{cart.coupon_code}: {problem}")

    balance = 0
    if user is not None and use_points:
        # The lock stops two checkouts from spending the same points.
        get_user_model().objects.select_for_update().get(pk=user.pk)
        balance = PointsEntry.balance_of(user)
    price = quote(goods_total, cart.coupon_code, balance, None if order.is_pickup else order.area)

    order.user = user
    order.goods_total = price.goods_total
    order.coupon_code = price.coupon_code
    order.coupon_discount = price.coupon_discount
    order.points_used = price.points_used
    order.delivery_fee = price.delivery_fee
    order.total = price.total
    order.save()
    for pk, quantity in wanted.items():
        # Conditional update: safe even on databases without row locks (SQLite).
        taken = Product.objects.filter(pk=pk, quantity__gte=quantity).update(
            quantity=F("quantity") - quantity, action=f"Sold on order {order.number}"
        )
        if not taken:
            raise CheckoutError(f"{products[pk]} has just sold out. Update your cart to continue.")
    OrderItem.objects.bulk_create(
        OrderItem(
            order=order,
            product=products[pk],
            name=products[pk].name,
            unit_size=products[pk].unit_size,
            price=products[pk].price,
            quantity=quantity,
        )
        for pk, quantity in wanted.items()
    )
    OrderEvent.objects.create(order=order, status=order.status, by=user)
    if price.points_used:
        PointsEntry.objects.create(
            user=user, order=order, points=-price.points_used, reason="Used at checkout"
        )
    transaction.on_commit(lambda: emails.order_placed(order))
    return order


def _move(order, to_status, by):
    """Change the status only if nobody else has since ``order`` was read."""
    moved = Order.objects.filter(pk=order.pk, status=order.status).update(status=to_status)
    if moved:
        order.status = to_status
        OrderEvent.objects.create(order=order, status=to_status, by=by)
    return bool(moved)


@transaction.atomic
def advance(order, to_status, by=None):
    """Move an order to its next status. Returns False if it is no longer the next step."""
    if order.next_status != to_status or not _move(order, to_status, by):
        return False
    if to_status == Order.Status.COMPLETED and order.user_id:
        earned = int((order.total - order.delivery_fee) // SPEND_PER_POINT_EARNED)
        if earned:
            PointsEntry.objects.create(
                user_id=order.user_id, order=order, points=earned, reason="Earned on your order"
            )
    return True


@transaction.atomic
def cancel(order, by=None, staff=False):
    """Cancel, put the stock back and return any points. Staff may cancel any open order."""
    allowed = order.is_open if staff else order.can_cancel
    if not allowed or not _move(order, Order.Status.CANCELLED, by):
        return False
    for item in order.items.exclude(product=None):
        Product.objects.filter(pk=item.product_id).update(
            quantity=F("quantity") + item.quantity, action=f"Returned from order {order.number}"
        )
    if order.points_used and order.user_id:
        PointsEntry.objects.create(
            user_id=order.user_id,
            order=order,
            points=order.points_used,
            reason="Returned from a cancelled order",
        )
    return True
