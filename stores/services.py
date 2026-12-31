"""Opening a store, and the links that let people into one."""

from urllib.parse import urlencode

import dns.exception
import dns.resolver
from django.conf import settings
from django.contrib.auth.models import User
from django.core import signing
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.text import slugify

from orders.models import Branch
from products.catalogue import parser
from products.models import Category, Department

from .addresses import origin
from .models import CustomDomain, Invitation, Membership, Role, Store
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


@transaction.atomic
def accept_invitation(invitation, user):
    """Add ``user`` to the team, or raise their role. Returns a problem or None."""
    # Locked, so two people cannot both take the plan's last place.
    store = Store.objects.select_for_update().get(pk=invitation.store_id)
    member = store.members.filter(user=user).first()
    if member is None and store.team_limit is not None:
        if store.members.count() >= store.team_limit:
            return "This store's team is full. Ask the owner to change plan."
    # Deleted first: of two people opening one link, only one gets in.
    used, _ = Invitation.objects.filter(pk=invitation.pk).delete()
    if not used:
        return "This invitation has already been used."
    if member is None:
        Membership.objects.create(store=store, user=user, role=invitation.role)
    elif Role(invitation.role).rank > Role(member.role).rank:
        member.role = invitation.role
        member.save(update_fields=["role"])
    return None


# Sessions are kept per host, so an owner coming from the platform's site needs a way in.


def _stamp(user):
    return user.last_login.isoformat() if user.last_login else ""


def entry_link(store, user, shop_page=None, mark=None):
    """A link that signs ``user`` in at the store. It works once, for a minute.

    It opens the back office on the platform's address or, for a shopper, ``shop_page`` on the
    store's own. A link for one of the two does not work on the other. A shopper's link works
    only in the browser with this ``mark``, so nobody can log others in to their own account.
    """
    host = store.host if shop_page else store.platform_host
    data = {"host": host, "user": user.pk, "seen": _stamp(user), "page": shop_page, "mark": mark}
    return f"{origin(host)}/enter/?{urlencode({'token': signing.dumps(data, salt=ENTRY_SALT)})}"


def read_entry(store, host, token, mark=None):
    """``(user, page)`` for a good link, else None. Signing in changes ``last_login``, which
    spends the link."""
    try:
        data = signing.loads(token, salt=ENTRY_SALT, max_age=ENTRY_SECONDS)
    except signing.BadSignature:
        return None
    user = User.objects.filter(pk=data["user"], is_active=True).first()
    if data["host"] != host or user is None or _stamp(user) != data["seen"]:
        return None
    if data["page"]:
        same_browser = mark and data["mark"] and constant_time_compare(mark, data["mark"])
        return (user, data["page"]) if same_browser else None
    team = user.is_superuser or store.members.filter(user=user).exists()
    return (user, "staff_home") if team else None


def _addresses(name):
    found = set()
    for kind in ("A", "AAAA"):
        try:
            found |= {answer.address for answer in dns.resolver.resolve(name, kind, lifetime=3)}
        except dns.exception.DNSException:
            continue
    return found


def leads_here(domain):
    """Whether a store's domain points at this platform's server."""
    ours = _addresses(domain.store.platform_host) | {settings.MARTSUMMIT_SERVER_IP}
    return bool(_addresses(domain.name) & ours)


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
    # Customers are sent to the domain once it is verified, so it has to work by then.
    if not leads_here(domain):
        return (
            "The TXT record is right, but the domain does not lead here yet. Check the second "
            "record, and turn off any proxy in front of it."
        )
    try:
        with transaction.atomic():
            CustomDomain.objects.filter(pk=domain.pk).update(verified_at=timezone.now())
    except IntegrityError:
        return "Another store already uses this domain. Contact support."
    return None
