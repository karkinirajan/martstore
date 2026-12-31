"""Subscriptions: starting a payment, settling it once, and extending the store's time."""

import calendar
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from products.models import Product
from stores.limits import team_size
from stores.mail import send
from stores.models import Role, Store

from . import gateways
from .models import Payment


class PlanTooSmall(Exception):
    """The store already uses more than the plan allows; the message is for the owner."""


def add_months(moment, months):
    """The same day ``months`` later, or that month's last day."""
    index = moment.month - 1 + months
    year, month = moment.year + index // 12, index % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


def price_of(plan, period):
    return plan.yearly_price if period == Payment.Period.YEAR else plan.monthly_price


def product_count(store):
    return Product.all_stores.filter(store=store).count()


def check_fits(store, plan):
    products = product_count(store)
    if plan.max_products is not None and products > plan.max_products:
        raise PlanTooSmall(
            f"You have {products:,} products and {plan.name} allows {plan.max_products:,}."
        )
    team = team_size(store)
    if plan.max_team is not None and team > plan.max_team:
        raise PlanTooSmall(
            f"Your team has {team} people, counting invitations, and {plan.name} allows "
            f"{plan.max_team}."
        )


def start(store, plan, period, gateway, user):
    check_fits(store, plan)
    return Payment.objects.create(
        store=store,
        plan=plan,
        period=period,
        amount=price_of(plan, period),
        gateway=gateway,
        started_by=user,
    )


def time_left(store, plan, now):
    """The time a store has already paid for, as time on ``plan``.

    Days on another plan count at the ratio of the monthly prices. Otherwise one month of the
    dearest plan would turn a whole year of the cheapest one into it.
    """
    left = max(timedelta(0), (store.paid_until or now) - now)
    if store.plan and store.plan != plan and plan.monthly_price:
        left = left * store.plan.monthly_price / plan.monthly_price
    return left


@transaction.atomic
def confirm(payment, transaction_id=""):
    """Mark a payment as paid and give the store its time. Safe to call twice."""
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.status == Payment.Status.PAID:
        return payment
    store = Store.objects.select_for_update().get(pk=payment.store_id)
    now = timezone.now()
    # Paying early adds to the time left; paying late starts from today.
    begins = now + time_left(store, payment.plan, now)
    store.paid_until = add_months(begins, 12 if payment.period == Payment.Period.YEAR else 1)
    store.plan = payment.plan
    store.save(update_fields=["paid_until", "plan"])
    payment.status = Payment.Status.PAID
    payment.transaction_id = transaction_id[:80]
    payment.paid_at = now
    payment.covers_until = store.paid_until
    payment.save()
    transaction.on_commit(lambda: _to_owners(store, "Payment received", "receipt", payment=payment))
    return payment


def settle(payment, give_up=True):
    """Ask the gateway about an open payment and record the answer. May raise GatewayError.

    ``give_up=False`` keeps an unpaid payment open: the owner may still be typing a PIN.
    """
    if payment.status == Payment.Status.PAID:
        return payment
    answer = gateways.check(payment)
    if answer.paid:
        return confirm(payment, answer.transaction_id)
    if answer.paid is False and give_up:
        # Only a payment that is still open: another request may have just confirmed it.
        Payment.objects.filter(pk=payment.pk, status=Payment.Status.STARTED).update(
            status=Payment.Status.FAILED
        )
        payment.refresh_from_db()
    return payment


def _to_owners(store, subject, template, **context):
    """Returns how many owners the email was sent to."""
    owners = store.members.filter(role=Role.OWNER).select_related("user")
    context |= {"store": store, "billing_url": store.url("billing")}
    addresses = [owner.user.email for owner in owners if owner.user.email]
    return sum(send(f"MartSummit: {subject}", template, context, to=to) for to in addresses)


def settle_open_payments():
    """For owners who paid but never came back to the site. Returns how many were settled."""
    now, settled = timezone.now(), 0
    open_payments = Payment.objects.filter(
        status=Payment.Status.STARTED,
        gateway__in=gateways.available(),
        created_at__lt=now - timedelta(minutes=5),
        created_at__gt=now - timedelta(days=7),
    ).select_related("store", "plan")
    for payment in open_payments:
        try:
            old = payment.created_at < now - timedelta(hours=2)
            settled += settle(payment, give_up=old).status != Payment.Status.STARTED
        except gateways.GatewayError as error:
            gateways.log.warning("Payment %s is still open: %s", payment.reference, error)
    return settled


def send_reminders(days=5):
    """One email per billing period, a few days before the plan ends."""
    now, sent = timezone.now(), 0
    ending = Store.objects.filter(
        is_complimentary=False, paid_until__gt=now, paid_until__lt=now + timedelta(days=days)
    )
    for store in ending:
        # Claimed first, so two runs at once cannot both send it.
        claimed = (
            Store.objects.filter(pk=store.pk)
            .exclude(reminded_for=store.paid_until)
            .update(reminded_for=store.paid_until)
        )
        if not claimed:
            continue
        if _to_owners(store, "Your plan ends soon", "renewal"):
            sent += 1
        else:  # try again on the next run
            Store.objects.filter(pk=store.pk).update(reminded_for=None)
    return sent
