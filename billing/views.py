from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe

from stores import throttle
from stores.access import role_of, role_required
from stores.models import Plan, Role

from . import gateways, services
from .models import Payment


@never_cache
@require_safe
@role_required(Role.OWNER)
def billing(request):
    store = request.store
    return render(
        request,
        "staff/billing.html",
        {
            "plans": Plan.objects.filter(is_active=True),
            "gateways": [(g, Payment.Gateway(g).label) for g in gateways.available()],
            "payments": store.payments.select_related("plan")[:24],
            "product_count": services.product_count(store),
            "team_count": store.members.count(),
        },
    )


@require_POST
@role_required(Role.OWNER)
def pay(request):
    """Start a payment and hand the owner over to the gateway."""
    store = request.store
    gateway, period = request.POST.get("gateway"), request.POST.get("period")
    plan = get_object_or_404(Plan, slug=request.POST.get("plan", ""), is_active=True)
    if gateway not in gateways.available() or period not in Payment.Period.values:
        messages.error(request, "Choose how long to pay for and which wallet to use.")
        return redirect("billing")
    if throttle.too_many("pay", str(store.pk), 20):
        messages.error(request, "Too many payment tries. Wait an hour and try again.")
        return redirect("billing")
    throttle.count("pay", str(store.pk), minutes=60)
    try:
        payment = services.start(store, plan, period, gateway, request.user)
        if gateway == "khalti":
            payment.gateway_id, address = gateways.khalti_start(
                payment, store.url("khalti_return"), store.base_url
            )
            payment.save(update_fields=["gateway_id"])
            return redirect(address)
    except services.PlanTooSmall as problem:
        messages.error(request, str(problem))
        return redirect("billing")
    except gateways.GatewayError:
        messages.error(request, "Khalti is not answering. Nothing was charged. Try again soon.")
        return redirect("billing")
    action, fields = gateways.esewa_form(
        payment,
        store.url("esewa_return", payment.reference),
        store.url("esewa_return", payment.reference),
    )
    return render(
        request, "staff/esewa.html", {"action": action, "fields": fields, "payment": payment}
    )


def _show(request, payment):
    """Settle the payment with the gateway's own server, then say what happened."""
    try:
        payment = services.settle(payment)
        waiting = payment.status == Payment.Status.STARTED
    except gateways.GatewayError as error:
        gateways.log.warning("Payment %s not settled: %s", payment.reference, error)
        waiting = True
    if role_of(request) == Role.OWNER:
        if payment.status == Payment.Status.PAID:
            messages.success(request, f"Paid. Your {payment.plan} plan is active.")
        elif waiting:
            messages.info(
                request, "Your payment is being checked. Come back to this page in a few minutes."
            )
        else:
            messages.error(request, "The payment was not completed. Nothing was charged.")
        return redirect("billing")
    return render(request, "staff/payment_result.html", {"payment": payment, "waiting": waiting})


# These two take no login: the session may have ended at the gateway, and they reveal only
# whether a payment whose secret reference the visitor already holds went through.


@never_cache
@require_safe
def esewa_return(request, reference):
    payment = get_object_or_404(
        request.store.payments.select_related("plan", "store"), reference=reference, gateway="esewa"
    )
    return _show(request, payment)


@never_cache
@require_safe
def khalti_return(request):
    pidx = request.GET.get("pidx", "")
    payment = get_object_or_404(
        request.store.payments.select_related("plan", "store").exclude(gateway_id=""),
        gateway_id=pidx,
        gateway="khalti",
    )
    return _show(request, payment)
