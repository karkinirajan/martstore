"""Files that search engines and browsers ask for: robots.txt, sitemaps and the web manifest."""

from django.contrib.sitemaps import views as sitemap_views
from django.http import Http404, HttpResponse, JsonResponse
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_safe

from stores import seo
from stores.sitemaps import PLATFORM_MAPS, STORE_MAPS

STORE_PRIVATE = [
    *("/cart/", "/checkout/", "/orders/", "/wishlist/", "/users/", "/staff/", "/inventory/"),
    *("/shop/suggest/", "/enter/", "/join/"),
]
PLATFORM_PRIVATE = ["/admin/", "/users/", "/my-stores/"]


@require_safe
@cache_control(max_age=3600, public=True)
def robots(request):
    store = request.store
    if store and not store.is_live:
        lines = ["User-agent: *", "Disallow: /"]
    else:
        private = STORE_PRIVATE if store else PLATFORM_PRIVATE
        lines = ["User-agent: *", *(f"Disallow: {path}" for path in private), ""]
        lines.append(f"Sitemap: {seo.base_url(request)}{reverse('sitemap')}")
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")


def _maps(request):
    if request.store is None:
        return PLATFORM_MAPS
    if not request.store.is_live:
        raise Http404
    return STORE_MAPS


@require_safe
def sitemap_index(request):
    return sitemap_views.index(request, _maps(request), sitemap_url_name="sitemap_section")


@require_safe
def sitemap_section(request, section):
    return sitemap_views.sitemap(request, _maps(request), section)


@require_safe
@cache_control(max_age=3600, public=True)
def manifest(request):
    store = request.store
    logo = [{"src": store.logo.url, "sizes": "any"}] if store and store.logo else None
    icons = logo or [
        {"src": static(f"brand/{name}.png"), "sizes": f"{size}x{size}", "type": "image/png"} | extra
        for name, size, extra in (
            ("icon-192", 192, {}),
            ("icon-512", 512, {}),
            ("icon-maskable-512", 512, {"purpose": "maskable"}),
        )
    ]
    return JsonResponse(
        {
            "name": store.name if store else "MartSummit",
            "short_name": store.name[:12].strip() if store else "MartSummit",
            "start_url": "/",
            "display": "standalone" if store else "browser",
            "background_color": "#ffffff",
            "theme_color": store.brand_colour if store else "#c8103f",
            "icons": icons,
        },
        content_type="application/manifest+json",
    )
