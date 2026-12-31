from datetime import timedelta

from django.utils import timezone

from stores import throttle
from stores.models import Attempt


def test_a_limit_lasts_its_full_time(db):
    for _ in range(3):
        throttle.count("login", "a", 60)
    assert throttle.too_many("login", "a", 3) and not throttle.too_many("login", "a", 4)
    assert not throttle.too_many("login", "b", 1)

    # Later tries neither shorten nor extend the hour.
    soon = timezone.now() + timedelta(minutes=1)
    Attempt.objects.update(ends_at=soon)
    throttle.count("login", "a", 60)
    row = Attempt.objects.get()
    assert (row.tries, row.ends_at) == (4, soon)

    Attempt.objects.update(ends_at=timezone.now())
    assert not throttle.too_many("login", "a", 1)
    throttle.count("login", "a", 60)
    assert Attempt.objects.get().tries == 1


def test_forgetting_and_clearing(db):
    throttle.count("login", "a", 15)
    throttle.count("login", "b", 15)
    throttle.forget("login", "a")
    assert not throttle.too_many("login", "a", 1)
    throttle.clear_ended()
    assert Attempt.objects.count() == 1
    Attempt.objects.update(ends_at=timezone.now())
    throttle.clear_ended()
    assert not Attempt.objects.exists()
