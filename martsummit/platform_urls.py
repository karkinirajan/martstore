"""Pages on the platform's own domain."""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from platform_site import views
from stores.views import discovery
from users.views import LoginView

urlpatterns = [
    path("", views.home, name="home"),
    path("features/", views.features, name="features"),
    path("pricing/", views.pricing, name="pricing"),
    path("help/", views.help_page, name="help"),
    path("contact/", views.contact, name="contact"),
    path("terms/", views.terms, name="terms"),
    path("privacy/", views.privacy, name="privacy"),
    path("start/", views.start, name="start"),
    path("my-stores/", views.my_stores, name="my_stores"),
    path("my-stores/<slug:slug>/", views.open_my_store, name="open_my_store"),
    # Accounts work the same on every host; here they lead to "Your stores".
    path("users/login/", LoginView.as_view(next_page="my_stores"), name="login"),
    path("users/register/", RedirectView.as_view(pattern_name="start"), name="register"),
    path("users/", include("users.urls")),
    path("", RedirectView.as_view(pattern_name="home"), name="index"),
    path("admin/", admin.site.urls),
    path("robots.txt", discovery.robots, name="robots"),
    path("sitemap.xml", discovery.sitemap_index, name="sitemap"),
    path("sitemap-<section>.xml", discovery.sitemap_section, name="sitemap_section"),
    path("site.webmanifest", discovery.manifest, name="manifest"),
]
handler404 = "platform_site.views.not_found"
