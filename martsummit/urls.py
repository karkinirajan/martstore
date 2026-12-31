"""Pages on a store's own address. The platform's are in ``platform_urls``."""

from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from stores.views import discovery

urlpatterns = [
    path("", include("stores.urls")),
    path("", include("products.urls")),
    path("", include("orders.urls")),
    path("users/", include("users.urls")),
    path("robots.txt", discovery.robots, name="robots"),
    path("sitemap.xml", discovery.sitemap_index, name="sitemap"),
    path("sitemap-<section>.xml", discovery.sitemap_section, name="sitemap_section"),
    path("site.webmanifest", discovery.manifest, name="manifest"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
