from django.conf import settings
from django.db import connection
from django.http import HttpResponse


def healthz(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return HttpResponse("ok", content_type="text/plain")


def tls_check(request):
    """Caddy asks this before it gets a certificate, so nobody can make us request strangers'."""
    from stores.middleware import find_store

    domain = request.GET.get("domain", "").lower()
    ours = {*settings.PLATFORM_HOSTS, f"www.{settings.MARTSUMMIT_DOMAIN}"}
    known = domain in ours or find_store(domain) is not None
    return HttpResponse(status=200 if known else 404)
