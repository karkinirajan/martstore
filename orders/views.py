from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from products.models import Product
from products.redirects import back_to, wants_json
from products.templatetags.store import money
from stores import throttle
from stores.access import role_of, role_required
from stores.models import Role
from stores.places import CURRENCIES

from . import services
from .cart import MAX_PER_LINE, Cart
from .forms import CheckoutForm, TrackForm, first_open_slot
from .models import Coupon, DeliveryArea, Order, PointsEntry

GUEST_ORDERS_KEY = "guest_orders"
TRACK_TRIES = 20  # wrong guesses per visitor in 15 minutes


# Cart


@never_cache
def cart_page(request):
    cart = Cart(request.session)
    return render(
        request,
        "orders/cart.html",
        {
            "cart": cart,
            "quote": services.quote(cart.goods_total, cart.coupon_code),
            "coupon_problem": (
                services.find_coupon(cart.coupon_code, cart.goods_total)[1]
                if cart.coupon_code
                else None
            ),
            "coupons": Coupon.running(),
        },
    )


@require_POST
def cart_set(request, id):
    """Set one product's quantity. ``quantity`` may be a number, ``+1`` or ``-1``."""
    product = get_object_or_404(Product.objects.on_sale_floor(), pk=id)
    cart = Cart(request.session)
    before = cart.quantities.get(product.pk, 0)
    text = request.POST.get("quantity", "+1").strip()[:6]
    try:
        asked = before + int(text) if text[:1] in "+-" and text else int(text)
    except ValueError:
        asked = before
    now = cart.set(product, asked)
    if asked > now:
        most = min(product.quantity, MAX_PER_LINE)
        message = f"{most} is the most you can order." if most else "This item is out of stock."
    elif now == 0:
        message = f"{product.name} removed from your cart."
    elif before == 0:
        message = f"{product.name} added to your cart."
    else:
        message = f"{product.name}: {now} in your cart."
    if wants_json(request):
        return JsonResponse(
            {
                "quantity": now,
                "count": cart.count,
                "total": money(cart.goods_total),
                "message": message,
                "limited": asked > now,
            }
        )
    (messages.warning if asked > now else messages.success)(request, message)
    return back_to(request, "cart")


@require_POST
def coupon(request):
    cart = Cart(request.session)
    if "remove" in request.POST:
        cart.coupon_code = ""
        messages.success(request, "Coupon removed.")
        return redirect("cart")
    found, problem = services.find_coupon(request.POST.get("code", "")[:30], cart.goods_total)
    if found:
        cart.coupon_code = found.code
        messages.success(request, f"{found.code} applied: {found.description}.")
    else:
        messages.error(request, problem)
    return redirect("cart")


# Checkout


def _checkout_defaults(user):
    """Start from the member's last order, so a repeat shop needs no typing."""
    date, slot = first_open_slot()
    start = {"method": "delivery", "payment": "cash", "date": date, "slot": slot}
    if user.is_authenticated:
        start |= {"name": user.get_full_name(), "email": user.email}
        last = user.orders.first()
        if last:
            start |= {"method": last.method, "payment": last.payment, "name": last.name}
            start |= {"phone": last.phone, "area": last.area_id, "address": last.address}
            start |= {"landmark": last.landmark, "branch": last.branch_id}
    return start


@never_cache
def checkout(request):
    cart = Cart(request.session)
    if not cart.lines:
        messages.info(request, "Your cart is empty. Add something first.")
        return redirect("cart")
    if cart.has_shortage:
        messages.warning(request, "Some items are low on stock. Update them to continue.")
        return redirect("cart")
    member = request.user if request.user.is_authenticated else None
    form = CheckoutForm(request.POST or None, initial=_checkout_defaults(request.user))
    if request.method == "POST" and form.is_valid():
        try:
            order = services.place_order(
                cart,
                form.save(commit=False),
                user=member,
                use_points=form.cleaned_data["use_points"],
                expected_goods_total=form.cleaned_data["expected_goods_total"],
            )
        except services.CheckoutError as problem:
            messages.error(request, str(problem))
            return redirect("cart")
        cart.clear()
        if member is None:
            _remember_guest_order(request, order)
        messages.success(request, f"Order {order.number} placed. Thank you!")
        return redirect(order)
    balance = PointsEntry.balance_of(request.user)
    price = services.quote(cart.goods_total, cart.coupon_code, balance)
    currency = CURRENCIES[request.store.currency]
    return render(
        request,
        "orders/checkout.html",
        {
            "form": form,
            "cart": cart,
            "quote": price,
            "points_balance": balance,
            # The page's script previews totals; the server prices the order again on submit.
            "pricing": {
                "currency": {"symbol": currency.symbol, "locale": currency.locale},
                "goods": float(price.goods_total),
                "coupon": float(price.coupon_discount),
                "points": price.points_used,
                "areas": {
                    area.pk: {
                        "fee": float(area.fee),
                        "freeOver": None if area.free_over is None else float(area.free_over),
                    }
                    for area in DeliveryArea.objects.filter(is_active=True)
                },
            },
        },
        status=200,
    )


# A customer's orders


def _remember_guest_order(request, order):
    known = request.session.get(GUEST_ORDERS_KEY, [])
    request.session[GUEST_ORDERS_KEY] = [*known[-19:], order.number]


def _own_order(request, number):
    """The order, if this visitor placed it or is staff. Anyone else gets a 404."""
    order = get_object_or_404(Order.objects.select_related("area", "branch"), number=number)
    user = request.user
    if role_of(request) or (user.is_authenticated and order.user_id == user.pk):
        return order
    if number in request.session.get(GUEST_ORDERS_KEY, []):
        return order
    raise Http404


@never_cache
def order_page(request, number):
    order = _own_order(request, number)
    reached = {event.status: event.created_at for event in order.events.all()}
    steps = [
        {"label": status.label, "at": reached.get(status), "done": status in reached}
        for status in order.route
    ]
    return render(
        request,
        "orders/order.html",
        {
            "order": order,
            "items": order.items.select_related("product"),
            "steps": steps,
            "cancelled_at": reached.get(Order.Status.CANCELLED),
        },
    )


@require_POST
def order_cancel(request, number):
    order = _own_order(request, number)
    if services.cancel(order, by=request.user if request.user.is_authenticated else None):
        messages.success(request, f"Order {order.number} cancelled.")
    else:
        messages.error(request, "This order is already packed, so it cannot be cancelled here.")
    return redirect(order)


@require_POST
def order_again(request, number):
    order = _own_order(request, number)
    cart = Cart(request.session)
    items = order.items.exclude(product=None)
    products = Product.objects.on_sale_floor().in_bulk([item.product_id for item in items])
    missed = order.items.count()
    for item in items:
        product = products.get(item.product_id)
        if product and product.in_stock:
            cart.add(product, item.quantity)
            missed -= 1
    if missed:
        messages.warning(request, f"{missed} item(s) are not available now and were left out.")
    else:
        messages.success(request, "Everything from that order is in your cart.")
    return redirect("cart")


@login_required
def my_orders(request):
    orders = request.user.orders.annotate(item_count=Count("items")).order_by("-created_at", "-id")
    page = Paginator(orders, 10).get_page(request.GET.get("page"))
    return render(
        request,
        "orders/my_orders.html",
        {
            "page": page,
            "page_numbers": page.paginator.get_elided_page_range(page.number, on_each_side=1),
            "points_balance": PointsEntry.balance_of(request.user),
            "points_entries": request.user.points_entries.select_related("order")[:8],
        },
    )


def track(request):
    form = TrackForm(request.POST or None)
    visitor = throttle.visitor_address(request)
    if request.method == "POST" and throttle.too_many("track", visitor, TRACK_TRIES):
        messages.error(request, "Too many tries. Wait 15 minutes and try again.")
        return render(request, "orders/track.html", {"form": TrackForm()}, status=429)
    if request.method == "POST" and form.is_valid():
        order = Order.objects.filter(**form.cleaned_data).first()
        if order:
            _remember_guest_order(request, order)
            return redirect(order)
        throttle.count("track", visitor, minutes=15)
        form.add_error(None, "No order matches that number and mobile number.")
    return render(request, "orders/track.html", {"form": form})


# Staff


@role_required(Role.STAFF)
def staff_orders(request):
    status = request.GET.get("status", "")
    orders = (
        Order.objects.select_related("area", "branch")
        .annotate(item_count=Count("items"))
        .order_by("-created_at", "-id")
    )
    counts = dict(Order.objects.order_by().values_list("status").annotate(Count("id")))
    if status in Order.Status.values:
        orders = orders.filter(status=status)
    page = Paginator(orders, 30).get_page(request.GET.get("page"))
    return render(
        request,
        "staff/orders.html",
        {
            "page": page,
            "page_numbers": page.paginator.get_elided_page_range(page.number, on_each_side=1),
            "chosen_status": status,
            "statuses": [
                {"value": value, "label": label, "count": counts.get(value, 0)}
                for value, label in Order.Status.choices
            ],
        },
    )


@role_required(Role.STAFF)
@require_POST
def staff_order_move(request, number):
    order = get_object_or_404(Order, number=number)
    to_status = request.POST.get("status", "")
    if to_status == Order.Status.CANCELLED:
        moved = services.cancel(order, by=request.user, staff=True)
    else:
        moved = services.advance(order, to_status, by=request.user)
    if moved:
        messages.success(request, f"{order.number}: {Order.Status(to_status).label}.")
    else:
        messages.error(request, f"{order.number} has already moved on. Check its current status.")
    return back_to(request, "staff_orders")
