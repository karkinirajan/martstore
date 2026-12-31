"""The back office of one store: overview, settings, team and domain."""

from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from orders.models import Branch, DeliveryArea, Order
from products.models import LOW_STOCK_AT, Product
from stores import services, throttle
from stores.access import role_required
from stores.forms import DomainForm, InvitationForm, StoreSettingsForm
from stores.limits import room_in_team
from stores.mail import send
from stores.models import CustomDomain, Invitation, Membership, Role


@require_safe
def enter(request):
    """Arrive from the platform's site already signed in."""
    user = services.read_entry(request.store, request.GET.get("token", ""))
    if user is None:
        messages.info(request, "That link has ended. Log in to open your store.")
        return redirect("login")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("staff_home")


def _setup_steps(store):
    areas, branches = (
        DeliveryArea.objects.filter(is_active=True),
        Branch.objects.exclude(address=store.city),
    )
    return [
        (
            "Add your logo and phone number",
            bool(store.logo and store.phone),
            reverse("store_settings"),
        ),
        ("Add products", Product.objects.on_sale_floor().exists(), reverse("import_products")),
        ("Set your delivery areas", areas.exists(), reverse("setup_list", args=["areas"])),
        (
            "Give your branch its full address",
            branches.exists(),
            reverse("setup_list", args=["branches"]),
        ),
        ("Choose a plan to open your store", store.is_live, reverse("billing")),
    ]


@require_safe
@role_required(Role.STAFF)
def home(request):
    today = timezone.localdate()
    sold = Order.objects.exclude(status=Order.Status.CANCELLED)
    week = sold.filter(created_at__date__gt=today - timedelta(days=7))
    waiting = [Order.Status.PLACED, Order.Status.CONFIRMED, Order.Status.PACKED]
    steps = _setup_steps(request.store)
    return render(
        request,
        "staff/home.html",
        {
            "today": sold.filter(created_at__date=today).aggregate(
                n=Count("id"), total=Sum("total")
            ),
            "week": week.aggregate(n=Count("id"), total=Sum("total")),
            "waiting": Order.objects.filter(status__in=waiting).count(),
            "stock": Product.objects.aggregate(
                low=Count("id", filter=Q(quantity__gt=0, quantity__lte=LOW_STOCK_AT)),
                out=Count("id", filter=Q(quantity__lte=0)),
            ),
            "newest": Order.objects.select_related("area", "branch")[:6],
            "steps": steps,
            "steps_left": sum(not done for _, done, _ in steps),
        },
    )


@role_required(Role.MANAGER)
def store_settings(request):
    form = StoreSettingsForm(
        request.POST or None, request.FILES or None, instance=_fresh(request.store)
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Store settings saved.")
        return redirect("store_settings")
    return render(request, "staff/settings.html", {"form": form})


def _fresh(store):
    """A copy for a form to change, so a rejected form cannot alter the page around it."""
    return type(store).objects.get(pk=store.pk)


# Team


@role_required(Role.OWNER)
def team(request):
    store = request.store
    form = InvitationForm(request.POST or None, instance=Invitation(store=store))
    if request.method == "POST" and form.is_valid():
        if room_in_team(store) == 0:
            messages.error(request, "Your plan's team limit is reached. Change plan to add more.")
            return redirect("team")
        # Anyone can open a store, so without this it could be used to send mail to strangers.
        if throttle.too_many("invite", str(store.pk), 20):
            messages.error(request, "Too many invitations. Wait an hour and try again.")
            return redirect("team")
        throttle.count("invite", str(store.pk), minutes=60)
        invitation = form.save()
        send(
            f"Join {store.name} on MartSummit",
            "invitation",
            {"store": store, "invitation": invitation, "url": store.url("join", invitation.token)},
            to=invitation.email,
        )
        messages.success(request, f"Invitation ready for {invitation.email}.")
        return redirect("team")
    waiting = [i for i in store.invitations.all() if not i.has_expired]
    return render(
        request,
        "staff/team.html",
        {
            "form": form,
            "members": store.members.select_related("user"),
            "invitations": [(i, store.url("join", i.token)) for i in waiting],
        },
    )


@require_POST
@role_required(Role.OWNER)
@transaction.atomic
def team_remove(request, id):
    members = request.store.members.select_for_update()
    member = get_object_or_404(members, pk=id)
    if member.role == Role.OWNER and members.filter(role=Role.OWNER).count() < 2:
        messages.error(request, "A store needs at least one owner.")
    else:
        member.delete()
        messages.success(request, f"{member.user} no longer works in this store.")
    return redirect("team")


@require_POST
@role_required(Role.OWNER)
def invitation_remove(request, id):
    get_object_or_404(request.store.invitations, pk=id).delete()
    messages.success(request, "Invitation withdrawn.")
    return redirect("team")


@login_required
def join(request, token):
    invitation = get_object_or_404(request.store.invitations, token=token)
    if invitation.has_expired:
        messages.error(request, "This invitation has ended. Ask the owner for a new one.")
        return redirect("index")
    if request.method == "POST":
        with transaction.atomic():
            # Deleted first: of two people opening one link, only one gets in.
            used, _ = Invitation.objects.filter(pk=invitation.pk).delete()
            if used:
                Membership.objects.get_or_create(
                    store=request.store, user=request.user, defaults={"role": invitation.role}
                )
        if used:
            messages.success(request, f"Welcome to {request.store.name}.")
            return redirect("staff_home")
        return redirect("index")
    return render(request, "staff/join.html", {"invitation": invitation})


# Domain


@role_required(Role.OWNER)
def domain(request):
    store = request.store
    form = DomainForm(request.POST or None, instance=CustomDomain(store=store))
    if request.method == "POST":
        if not store.has_own_domain_right:
            messages.error(request, "Your plan does not include your own domain.")
            return redirect("billing")
        if form.is_valid():
            form.save()
            messages.success(request, "Domain added. Now set its DNS records.")
            return redirect("domain")
    return render(
        request,
        "staff/domain.html",
        {"form": form, "domains": store.domains.all(), "server_ip": settings.MARTSUMMIT_SERVER_IP},
    )


@require_POST
@role_required(Role.OWNER)
def domain_verify(request, id):
    claim = get_object_or_404(request.store.domains, pk=id)
    if throttle.too_many("dns", str(request.store.pk), 20):
        messages.error(request, "Too many checks. Wait an hour and try again.")
        return redirect("domain")
    throttle.count("dns", str(request.store.pk), minutes=60)
    if not request.store.has_own_domain_right:
        problem = "Your plan does not include your own domain."
    else:
        problem = services.verify_domain(claim)
    if problem:
        messages.error(request, problem)
    else:
        messages.success(request, f"{claim.name} is verified and is now your store's address.")
    return redirect("domain")


@require_POST
@role_required(Role.OWNER)
def domain_remove(request, id):
    get_object_or_404(request.store.domains, pk=id).delete()
    messages.success(request, "Domain removed.")
    return redirect("domain")
