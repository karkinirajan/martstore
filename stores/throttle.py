"""Limits on how often one visitor may try something, kept in the shared cache."""

import hashlib
import time

from django.core.cache import cache


def visitor_address(request):
    """The address our own proxy saw. Earlier entries in the header can be forged."""
    forwarded = request.headers.get("X-Forwarded-For", "")
    return forwarded.rpartition(",")[2].strip() or request.META.get("REMOTE_ADDR", "")


def _key(name, who):
    return f"throttle:{name}:{hashlib.sha256(who.encode()).hexdigest()[:32]}"


def too_many(name, who, limit):
    return _read(_key(name, who))[0] >= limit


def _read(key):
    tries, ends = cache.get(key) or (0, 0)
    return (tries, ends) if ends > time.time() else (0, 0)


def count(name, who, minutes):
    """Add one try. The count ends ``minutes`` after the first, however many follow."""
    # cache.incr() is not used: on the database cache it cuts the time left to five minutes.
    key, now = _key(name, who), time.time()
    tries, ends = _read(key)
    if not tries:
        ends = now + minutes * 60
    cache.set(key, (tries + 1, ends), max(1, ends - now))


def forget(name, who):
    cache.delete(_key(name, who))
