from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from billing import gateways
from stores import seo, services, throttle
from stores.forms import NewStoreForm, OwnerForm
from stores.mail import send
from stores.models import Plan, Store

from .content import FEATURES, QUESTIONS
from .forms import EnquiryForm

MAX_STORES_EACH = 10
SIGN_UPS = 10  # new stores from one address in an hour


def page(request, template, title, description, data=(), status=200, **context):
    context |= {
        "meta": {
            "title": title,
            "description": description,
            "image": seo.share_image(request),
        },
        "structured": [seo.as_script(item) for item in data],
    }
    return render(request, f"platform/{template}.html", context, status=status)


def _plans():
    return Plan.objects.filter(is_active=True)


def _organisation(request):
    base = seo.base_url(request)
    contact = settings.MARTSUMMIT_SUPPORT_EMAIL or settings.MARTSUMMIT_SUPPORT_PHONE
    return seo.structured(
        "Organization",
        **{"@id": f"{base}/#organisation"},
        name="MartSummit",
        url=base + "/",
        logo=base + static("brand/icon-512.png"),
        description="Online stores for marts and grocery shops.",
        contactPoint={
            "@type": "ContactPoint",
            "contactType": "customer support",
            **(
                {"email": settings.MARTSUMMIT_SUPPORT_EMAIL}
                if settings.MARTSUMMIT_SUPPORT_EMAIL
                else {}
            ),
            **(
                {"telephone": settings.MARTSUMMIT_SUPPORT_PHONE}
                if settings.MARTSUMMIT_SUPPORT_PHONE
                else {}
            ),
        }
        if contact
        else None,
    )


@require_safe
def home(request):
    base = seo.base_url(request)
    site = seo.structured(
        "WebSite", name="MartSummit", url=base + "/", publisher={"@id": f"{base}/#organisation"}
    )
    return page(
        request,
        "home",
        "MartSummit: online stores for marts in Nepal and beyond",
        "Open an online store for your mart or grocery shop. Your own address and brand, orders, "
        "stock and delivery in one place, with no commission on orders.",
        data=[_organisation(request), site],
        features=FEATURES[:4],
        plans=_plans(),
    )


@require_safe
def features(request):
    return page(
        request,
        "features",
        "Features: orders, stock and delivery for marts | MartSummit",
        "See what a MartSummit store does: departments in English and Nepali, stock that never "
        "oversells, delivery areas, pickup, coupons, club points and staff roles.",
        data=[seo.breadcrumbs(request, [("Home", "/"), ("Features", request.path)])],
        features=FEATURES,
    )


@require_safe
def pricing(request):
    plans = list(_plans())
    base = seo.base_url(request)
    product = seo.structured(
        "SoftwareApplication",
        name="MartSummit",
        url=base + "/",
        applicationCategory="BusinessApplication",
        operatingSystem="Web",
        offers=[
            {
                "@type": "Offer",
                "name": f"{plan.name}, 1 month",
                "price": str(plan.monthly_price),
                "priceCurrency": "NPR",
                "url": base + request.path,
            }
            for plan in plans
        ],
    )
    return page(
        request,
        "pricing",
        "Pricing for online mart and grocery stores | MartSummit",
        "Simple monthly or yearly plans in Nepali rupees, paid by eSewa or Khalti. Set up your "
        "store for free and pay when you open. No commission on orders.",
        data=[product, seo.breadcrumbs(request, [("Home", "/"), ("Pricing", request.path)])],
        plans=plans,
        can_pay_online=bool(gateways.available()),
    )


@require_safe
def help_page(request):
    questions = seo.structured(
        "FAQPage",
        mainEntity=[
            {
                "@type": "Question",
                "name": question,
                "acceptedAnswer": {"@type": "Answer", "text": answer},
            }
            for question, answer in QUESTIONS
        ],
    )
    return page(
        request,
        "help",
        "Help: opening and running your store | MartSummit",
        "Answers about opening a MartSummit store: adding products, customer payments, plans, "
        "your own domain, and opening outside Nepal.",
        data=[questions],
        questions=QUESTIONS,
    )


def contact(request):
    form = EnquiryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        visitor = throttle.visitor_address(request)
        if throttle.too_many("contact", visitor, 5):
            messages.error(request, "You have sent several messages. Try again in an hour.")
            return redirect("contact")
        throttle.count("contact", visitor, minutes=60)
        if not form.cleaned_data["website"]:
            enquiry = form.save()
            if settings.MARTSUMMIT_SUPPORT_EMAIL:
                send(
                    f"Message from {enquiry.name}",
                    "enquiry",
                    {"enquiry": enquiry},
                    to=settings.MARTSUMMIT_SUPPORT_EMAIL,
                    reply_to=enquiry.email,
                )
        messages.success(request, "Thank you. We have your message and will reply by email.")
        return redirect("contact")
    return page(
        request,
        "contact",
        "Contact MartSummit",
        "Ask about opening an online store for your mart, moving an existing shop, or plans for "
        "several branches.",
        form=form,
    )


@require_safe
def terms(request):
    return page(
        request,
        "terms",
        "Terms of service | MartSummit",
        "The terms for opening and running a store on MartSummit.",
    )


@require_safe
def privacy(request):
    return page(
        request,
        "privacy",
        "Privacy | MartSummit",
        "What MartSummit stores about store owners and shoppers, why, and who can see it.",
    )


def start(request):
    """Open a store: a new account if needed, the store itself, then straight into it."""
    known = request.user.is_authenticated
    owner_form = None if known else OwnerForm(request.POST or None)
    store_form = NewStoreForm(request.POST or None)
    if request.method == "POST":
        visitor = throttle.visitor_address(request)
        if throttle.too_many("start", visitor, SIGN_UPS):
            messages.error(request, "Too many new stores from here. Try again in an hour.")
            return redirect("start")
        if known and request.user.memberships.count() >= MAX_STORES_EACH:
            messages.error(request, "You have reached the most stores one account can open.")
            return redirect("my_stores")
        # Both are checked, so every problem shows at once.
        if all([store_form.is_valid(), known or owner_form.is_valid()]):
            throttle.count("start", visitor, minutes=60)
            with transaction.atomic():
                user = request.user if known else owner_form.save()
                store = services.open_store(store_form.save(commit=False), user)
            if not known:
                login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            return redirect(services.entry_link(store, request.user))
    return page(
        request,
        "start",
        "Open your online store | MartSummit",
        "Name your store, choose its web address and start adding products. Setting up is free.",
        owner_form=owner_form,
        store_form=store_form,
    )


@login_required
def my_stores(request):
    memberships = request.user.memberships.select_related("store__plan").prefetch_related(
        "store__domains"
    )
    return page(request, "my_stores", "Your stores | MartSummit", "", memberships=list(memberships))


@never_cache
@require_safe
@login_required
def open_my_store(request, slug):
    stores = Store.objects.select_related("plan")
    if not request.user.is_superuser:
        stores = stores.filter(members__user=request.user)
    return redirect(services.entry_link(get_object_or_404(stores, slug=slug), request.user))


def not_found(request, exception=None):
    return page(request, "404", "Page not found | MartSummit", "", status=404)
