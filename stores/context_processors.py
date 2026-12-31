from django.conf import settings

from . import seo
from .access import has_role, role_of
from .models import Role


def site(request):
    """Which site this page belongs to, and what its <head> needs."""
    store = getattr(request, "store", None)
    context = {
        "store": store,
        "site_name": store.name if store else "MartSummit",
        "base_template": "base.html" if store else "platform/base.html",
        "platform_url": (
            f"{settings.MARTSUMMIT_SCHEME}://{settings.MARTSUMMIT_DOMAIN}{settings.MARTSUMMIT_PORT}"
        ),
        "canonical": seo.canonical(request),
        "is_private_page": seo.is_private(request),
        "support_email": settings.MARTSUMMIT_SUPPORT_EMAIL,
        "support_phone": settings.MARTSUMMIT_SUPPORT_PHONE,
        "platform_address": settings.MARTSUMMIT_ADDRESS,
        "google_verification": (
            store.google_verification if store else settings.MARTSUMMIT_GOOGLE_VERIFICATION
        ),
    }
    if store and hasattr(request, "user"):
        context |= {
            "is_team": role_of(request) is not None,
            "is_manager": has_role(request, Role.MANAGER),
            "is_owner": has_role(request, Role.OWNER),
        }
    return context
