import time

import pytest
from django.core.cache import caches
from django.core.management import call_command

from stores import throttle


@pytest.fixture(params=["locmem.LocMemCache", "db.DatabaseCache"])
def cache(request, settings, monkeypatch):
    """The limits are kept in memory while developing and in the database in production."""
    settings.CACHES = {
        "default": {
            "BACKEND": f"django.core.cache.backends.{request.param}",
            "LOCATION": "throttle_cache",
        }
    }
    call_command("createcachetable", verbosity=0)
    monkeypatch.setattr(throttle, "cache", caches["default"])
    caches["default"].clear()


def test_a_limit_lasts_its_full_time(cache, monkeypatch):
    start = time.time()
    clock = [start]
    monkeypatch.setattr(time, "time", lambda: clock[0])
    for _ in range(3):
        throttle.count("login", "a", 60)
    # Later tries neither shorten nor extend the hour.
    clock[0] = start + 50 * 60
    assert throttle.too_many("login", "a", 3)
    throttle.count("login", "a", 60)
    clock[0] = start + 59 * 60
    assert throttle.too_many("login", "a", 4) and not throttle.too_many("login", "b", 1)
    clock[0] = start + 61 * 60
    assert not throttle.too_many("login", "a", 1)


def test_forgetting_a_count(cache):
    throttle.count("login", "a", 15)
    throttle.forget("login", "a")
    assert not throttle.too_many("login", "a", 1)
