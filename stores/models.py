import secrets
from datetime import timedelta
from zoneinfo import available_timezones

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from .addresses import is_office, origin
from .places import COUNTRIES, CURRENCIES
from .validators import (
    dark_enough_for_white_text,
    domain_name,
    google_token,
    reasonable_image,
    web_name,
)

GRACE = timedelta(days=3)
INVITATION_LASTS = timedelta(days=7)


def new_token():
    return secrets.token_urlsafe(32)


def known_time_zone(value):
    if value not in available_timezones():
        raise ValidationError("Enter a time zone such as Asia/Kathmandu.")


class Plan(models.Model):
    """What a store pays MartSummit, and what it may use. Prices are in Nepali rupees."""

    name = models.CharField(max_length=40, unique=True)
    slug = models.SlugField(max_length=40, unique=True)
    summary = models.CharField(max_length=140, blank=True)
    monthly_price = models.PositiveIntegerField(validators=[MinValueValidator(10)])
    yearly_price = models.PositiveIntegerField(validators=[MinValueValidator(10)])
    max_products = models.PositiveIntegerField(
        null=True, blank=True, help_text="Leave empty for no limit."
    )
    max_team = models.PositiveIntegerField(
        null=True, blank=True, help_text="People with staff access, the owner included."
    )
    custom_domain = models.BooleanField(default=False)
    position = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField("on sale", default=True)

    class Meta:
        ordering = ["position", "monthly_price"]

    def __str__(self):
        return self.name


class Store(models.Model):
    """One shop on the platform. Everything it sells and every order it takes points here."""

    name = models.CharField(max_length=80)
    slug = models.CharField("web address", max_length=40, unique=True, validators=[web_name])
    tagline = models.CharField(max_length=120, blank=True)
    about = models.TextField(max_length=3000, blank=True)
    policies = models.TextField(
        "returns and other policies",
        max_length=5000,
        blank=True,
        help_text="Shown to customers on your About page.",
    )
    logo = models.ImageField(upload_to="stores/logos", blank=True, validators=[reasonable_image])
    brand_colour = models.CharField(
        max_length=7, default="#c8103f", validators=[dark_enough_for_white_text]
    )

    email = models.EmailField("contact email", blank=True)
    phone = models.CharField("contact phone", max_length=30, blank=True)
    address = models.CharField(max_length=160, blank=True)
    city = models.CharField(max_length=60)
    country = models.CharField(
        max_length=2, default="NP", choices=[(code, c.name) for code, c in COUNTRIES.items()]
    )
    currency = models.CharField(
        max_length=3, default="NPR", choices=[(code, code) for code in CURRENCIES]
    )
    time_zone = models.CharField(
        max_length=40, default="Asia/Kathmandu", validators=[known_time_zone]
    )
    facebook = models.URLField(blank=True)
    instagram = models.URLField(blank=True)
    tiktok = models.URLField("TikTok", blank=True)

    meta_title = models.CharField(
        "search title", max_length=70, blank=True, help_text="Leave empty to use a good default."
    )
    meta_description = models.CharField("search description", max_length=160, blank=True)
    google_verification = models.CharField(
        "Google Search Console code", max_length=100, blank=True, validators=[google_token]
    )

    plan = models.ForeignKey(
        Plan, on_delete=models.PROTECT, null=True, blank=True, related_name="stores"
    )
    paid_until = models.DateTimeField(null=True, blank=True)
    is_complimentary = models.BooleanField(
        default=False, help_text="Stays open without paying, with no plan limits."
    )
    is_suspended = models.BooleanField(
        default=False, help_text="Closes the shop to customers whatever has been paid."
    )
    reminded_for = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def is_live(self):
        """Open to customers: paid up (with a few days' grace) or complimentary."""
        if self.is_suspended:
            return False
        paid = self.paid_until is not None and self.paid_until + GRACE > timezone.now()
        return self.is_complimentary or paid

    @property
    def is_overdue(self):
        return (
            not self.is_complimentary
            and self.paid_until is not None
            and self.paid_until <= timezone.now()
        )

    @property
    def platform_host(self):
        return f"{self.slug}.{settings.MARTSUMMIT_DOMAIN}"

    @property
    def host(self):
        """The one address customers and search engines should use for the shop."""
        if self.has_own_domain_right:
            domain = next((d.name for d in self.domains.all() if d.is_verified), None)
            if domain:
                return domain
        return self.platform_host

    @property
    def base_url(self):
        return origin(self.host)

    def url(self, name, *args):
        """A full address, on whichever of the store's hosts serves that page."""
        path = reverse(name, urlconf="martsummit.urls", args=args)
        return origin(self.platform_host if is_office(path) else self.host) + path

    @property
    def has_own_domain_right(self):
        return self.is_complimentary or bool(self.plan and self.plan.custom_domain)

    @property
    def product_limit(self):
        """None means no limit. A store still being set up may add products freely."""
        return None if self.is_complimentary or self.plan is None else self.plan.max_products

    @property
    def team_limit(self):
        return None if self.is_complimentary or self.plan is None else self.plan.max_team


class CustomDomain(models.Model):
    """A store's own domain. It is served only after a DNS record proves who controls it."""

    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="domains")
    name = models.CharField(max_length=253, validators=[domain_name])
    token = models.CharField(max_length=64, default=new_token, editable=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            # Unverified claims may repeat, so nobody can block a domain they do not control.
            models.UniqueConstraint(
                fields=["name"],
                condition=models.Q(verified_at__isnull=False),
                name="one_store_per_verified_domain",
            ),
            models.UniqueConstraint(fields=["store", "name"], name="one_claim_per_store_domain"),
        ]

    def __str__(self):
        return self.name

    @property
    def is_verified(self):
        return self.verified_at is not None

    @property
    def record_name(self):
        return f"_martsummit.{self.name}"


class Role(models.TextChoices):
    STAFF = "staff", "Staff: orders, and a view of the stock"
    MANAGER = "manager", "Manager: also products, offers and store settings"
    OWNER = "owner", "Owner: also the team, domain and billing"

    @property
    def rank(self):
        return list(Role).index(self)


class Membership(models.Model):
    """A person who works for a store."""

    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    role = models.CharField(max_length=10, choices=Role)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["store", "id"]
        constraints = [
            models.UniqueConstraint(fields=["store", "user"], name="one_membership_per_store")
        ]

    def __str__(self):
        return f"{self.user}, {self.role} of {self.store}"

    @property
    def role_name(self):
        return Role(self.role).label.split(":")[0]


class Invitation(models.Model):
    """A one-time link that adds whoever opens it to the team."""

    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="invitations")
    email = models.EmailField()
    role = models.CharField(max_length=10, choices=[(r.value, r.label) for r in Role][:2])
    token = models.CharField(max_length=64, unique=True, default=new_token, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.email} to {self.store}"

    @property
    def has_expired(self):
        return self.created_at + INVITATION_LASTS < timezone.now()

    @property
    def role_name(self):
        return Role(self.role).label.split(":")[0]


class Attempt(models.Model):
    """How often something limited was tried. See ``stores.throttle``."""

    key = models.CharField(max_length=80, unique=True)
    tries = models.PositiveIntegerField(default=0)
    ends_at = models.DateTimeField(db_index=True)

    def __str__(self):
        return f"{self.key}: {self.tries}"
