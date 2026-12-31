"""Which of a store's two addresses serves a page.

A store's own domain belongs to its owner, who can read all that passes through it. So that
domain serves the shop only. Logging in, accounts and the back office stay on the platform's
address, ``<store>.<platform domain>``. They also keep working there if the domain breaks.
"""

from django.conf import settings

OFFICE = (
    *("/staff/", "/inventory/", "/addnew/", "/edit/", "/update/", "/delete/"),
    *("/join/", "/users/"),
)
# On a store's own domain: marks the browser that left to log in.
MARK_COOKIE = "login_from"


def is_office(path):
    # Each address has its own session, so each needs its own way to end it.
    return path.startswith(OFFICE) and not path.startswith("/users/logout/")


def origin(host):
    return f"{settings.MARTSUMMIT_SCHEME}://{host}{settings.MARTSUMMIT_PORT}"
