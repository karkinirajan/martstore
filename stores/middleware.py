"""Turns the host name of a request into the store it is for."""

from urllib.parse import urlencode

from django.conf import settings
from django.http import HttpResponse, HttpResponsePermanentRedirect
from django.shortcuts import redirect, render
from django.utils import timezone

from .access import role_of
from .addresses import MARK_COOKIE, is_office, origin
from .models import CustomDomain, Store, new_token
from .scoping import use_store
from .views.internal import healthz, tls_check

PLATFORM_URLS = "martsummit.platform_urls"
# Answered on any host: the load balancer and Caddy call these by the container's address.
INTERNAL = {"/internal/healthz": healthz, "/internal/tls-check": tls_check}


def find_store(host):
    """The store that answers on ``host``, or None."""
    stores = Store.objects.select_related("plan").prefetch_related("domains")
    suffix = f".{settings.MARTSUMMIT_DOMAIN}"
    if host.endswith(suffix):
        return stores.filter(slug=host.removesuffix(suffix)).first()
    claim = CustomDomain.objects.filter(name=host, verified_at__isnull=False).first()
    return stores.get(pk=claim.store_id) if claim else None


class StoreMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path in INTERNAL:
            return INTERNAL[request.path](request)
        host = request.get_host().rpartition(":")[0] or request.get_host()
        host = host.lower().rstrip(".")
        request.store, request.site_host = None, host

        if host in settings.PLATFORM_HOSTS:
            request.urlconf = PLATFORM_URLS
            return self.get_response(request)
        if host == f"www.{settings.MARTSUMMIT_DOMAIN}":
            return self._move(request, settings.MARTSUMMIT_DOMAIN)

        store = find_store(host)
        if store is None:
            return HttpResponse(
                "There is no store at this address.", status=404, content_type="text/plain"
            )
        # One address for each page, so search engines never see the same shop twice.
        if host not in (store.host, store.platform_host):
            return self._move(request, store.host)
        if host != store.platform_host and is_office(request.path):
            return self._to_office(request, store)
        request.store = store
        with use_store(store), timezone.override(store.time_zone):
            return self.get_response(request)

    @staticmethod
    def _to_office(request, store):
        """Send a visitor on. One who may log in gets a mark, so only they can use the link back."""
        if not request.path.startswith("/users/"):
            return redirect(origin(store.platform_host) + request.get_full_path())
        mark = request.COOKIES.get(MARK_COOKIE) or new_token()
        path = request.get_full_path()
        path += ("&" if "?" in path else "?") + urlencode({"from": mark})
        response = redirect(origin(store.platform_host) + path)
        response.set_cookie(
            MARK_COOKIE,
            mark,
            secure=settings.SESSION_COOKIE_SECURE,
            httponly=True,
            samesite="Lax",
        )
        return response

    @staticmethod
    def _move(request, host):
        response = HttpResponsePermanentRedirect(origin(host) + request.get_full_path())
        # A store may drop its own domain later, so browsers must ask again each time.
        response["Cache-Control"] = "no-cache"
        return response


class SessionPlaceMiddleware:
    """Ties a session to the host it began on.

    All sessions are in one table, and a store's owner controls the traffic of their own domain.
    Without this, a session cookie seen there would work in every other store.
    """

    KEY = "_host"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        here = request.site_host
        if not request.session.is_empty() and request.session.get(self.KEY) != here:
            request.session.flush()
        response = self.get_response(request)
        if request.session.modified and not request.session.is_empty():
            request.session[self.KEY] = here
        return response


class OpeningHoursMiddleware:
    """Shows a notice in place of a store that is not open yet, or whose plan has ended.

    Also sends customers on to a store's own domain. The team may use the whole shop on the
    platform's address, where they are logged in.
    """

    # Served on both addresses: the login page needs them, and a browser would not follow a
    # redirect to another site for them.
    BOTH_ADDRESSES = {"enter", "logout", "suggest", "manifest", "logo_icon"}
    ALWAYS_OPEN = {
        *("login", "logout", "register", "enter", "join", "robots", "manifest", "logo_icon"),
        *("password_reset", "password_reset_done", "password_reset_confirm"),
        "password_reset_complete",
        # A gateway's return page checks the payment itself; the visitor may have been logged out.
        *("esewa_return", "khalti_return"),
    }

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.store and not request.store.is_live:
            response["X-Robots-Tag"] = "noindex"
        return response

    def process_view(self, request, view, args, kwargs):
        store = request.store
        if store is None or role_of(request):
            return None
        if (
            request.site_host != store.host
            and request.method in ("GET", "HEAD")
            and not is_office(request.path)
            and request.resolver_match.url_name not in self.BOTH_ADDRESSES
        ):
            return StoreMiddleware._move(request, store.host)
        if store.is_live:
            return None
        if request.resolver_match.url_name in self.ALWAYS_OPEN:
            return None
        return render(request, "store/closed.html", status=503)
