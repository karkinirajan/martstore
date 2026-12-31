"""Limits on how often one visitor may try something, counted in the database."""

import hashlib
from datetime import timedelta

from django.db.models import F
from django.utils import timezone

from .models import Attempt


def visitor_address(request):
    """The address our own proxy saw. Earlier entries in the header can be forged."""
    forwarded = request.headers.get("X-Forwarded-For", "")
    return forwarded.rpartition(",")[2].strip() or request.META.get("REMOTE_ADDR", "")


def _key(name, who):
    return f"{name}:{hashlib.sha256(who.encode()).hexdigest()}"


def too_many(name, who, limit):
    now = timezone.now()
    return Attempt.objects.filter(key=_key(name, who), ends_at__gt=now, tries__gte=limit).exists()


def count(name, who, minutes):
    """Add one try. The count ends ``minutes`` after the first, however many follow."""
    key, now = _key(name, who), timezone.now()
    ends = now + timedelta(minutes=minutes)
    # Added by the database itself, so tries made at the same moment are all counted.
    Attempt.objects.get_or_create(key=key, defaults={"ends_at": ends})
    Attempt.objects.filter(key=key, ends_at__lte=now).update(tries=0, ends_at=ends)
    Attempt.objects.filter(key=key).update(tries=F("tries") + 1)


def forget(name, who):
    Attempt.objects.filter(key=_key(name, who)).delete()


def clear_ended():
    Attempt.objects.filter(ends_at__lte=timezone.now()).delete()
