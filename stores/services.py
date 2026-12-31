"""Opening a store, and the links that let people into one."""

import dns.exception
import dns.resolver
from django.contrib.auth.models import User
from django.core import signing
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.text import slugify

from orders.models import Branch
from products.catalogue import parser
from products.models import Category, Department

from .models import CustomDomain, Membership, Role
from .scoping import use_store

ENTRY_SALT = "stores.enter"
ENTRY_SECONDS = 60


@transaction.atomic
def open_store(store, owner):
    """Save a new store with its owner, empty shelves to fill and one branch."""
    store.email = store.email or owner.email
    store.save()
    Membership.objects.create(store=store, user=owner, role=Role.OWNER)
    with use_store(store):
        stock_shelves(parser.load())
        Branch.objects.create(
            name=store.name,
            address=store.address or store.city,
            city=store.city,
            hours="Every day, 7 am to 9 pm",
            phone=store.phone,
        )
    return store


def stock_shelves(aisles):
    """Create or update the standard departments and categories. Returns categories by name."""
    found = {}
    for aisle in aisles:
        department, _ = Department.objects.update_or_create(
            slug=slugify(aisle.name),
            defaults={
                "name": aisle.name,
                "name_ne": aisle.name_ne,
                "tagline": aisle.tagline,
                "color": aisle.sign_colour,
                "aisle": aisle.number,
                "art": aisle.art,
                "art_color": aisle.art_colour,
                "art_accent": aisle.art_accent,
            },
        )
        for position, shelf in enumerate(aisle.shelves, start=1):
            face = shelf.items[0]
            found[shelf.name], _ = Category.objects.update_or_create(
                slug=slugify(shelf.name),
                defaults={
                    "department": department,
                    "name": shelf.name,
                    "name_ne": shelf.name_ne,
                    "keywords": shelf.keywords,
                    "position": position,
                    "art": face.art,
                    "art_color": face.colour,
                    "art_accent": face.accent,
                },
            )
    return found


# Sessions are kept per host, so an owner coming from the platform's site needs a way in.


def _stamp(user):
    return user.last_login.isoformat() if user.last_login else ""


def entry_link(store, user):
    """A link that signs ``user`` in at the store. It works once, for a minute."""
    token = signing.dumps(
        {"store": store.pk, "user": user.pk, "seen": _stamp(user)}, salt=ENTRY_SALT
    )
    return f"{store.url('enter')}?token={token}"


def read_entry(store, token):
    """The user a link is for, or None. Signing in changes ``last_login`` and spends the link."""
    try:
        data = signing.loads(token, salt=ENTRY_SALT, max_age=ENTRY_SECONDS)
    except signing.BadSignature:
        return None
    user = User.objects.filter(pk=data["user"], is_active=True).first()
    if data["store"] != store.pk or user is None or _stamp(user) != data["seen"]:
        return None
    allowed = user.is_superuser or store.members.filter(user=user).exists()
    return user if allowed else None


def verify_domain(domain):
    """Check the DNS record that proves the owner controls the domain. Returns a problem or None."""
    try:
        answers = dns.resolver.resolve(domain.record_name, "TXT", lifetime=8)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return "We cannot see the TXT record yet. DNS changes can take a few hours."
    except dns.exception.DNSException:
        return "The DNS lookup failed. Try again in a few minutes."
    values = {b"".join(answer.strings).decode("ascii", "replace") for answer in answers}
    if domain.token not in values:
        return "The TXT record is there, but its value is different. Copy the value again."
    try:
        with transaction.atomic():
            CustomDomain.objects.filter(pk=domain.pk).update(verified_at=timezone.now())
    except IntegrityError:
        return "Another store already uses this domain. Contact support."
    return None
