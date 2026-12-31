"""The platform team's admin. It works across every store, so only superusers may open it."""

from django.contrib import admin
from django.contrib.admin.apps import AdminConfig


class PlatformAdminSite(admin.AdminSite):
    site_header = "MartSummit admin"
    site_title = "MartSummit"
    index_title = "Platform"

    def has_permission(self, request):
        return request.user.is_active and request.user.is_superuser


class PlatformAdminConfig(AdminConfig):
    default_site = "martsummit.admin.PlatformAdminSite"


class AcrossStoresAdmin(admin.ModelAdmin):
    """Shows a store-owned model for all stores; the normal manager sees only the current one."""

    def get_queryset(self, request):
        rows = self.model.all_stores.all()
        ordering = self.get_ordering(request)
        return rows.order_by(*ordering) if ordering else rows

    def get_list_display(self, request):
        return ("store", *super().get_list_display(request))

    def get_list_display_links(self, request, list_display):
        return self.list_display_links or (list_display[1],)

    def get_list_filter(self, request):
        return (("store", admin.RelatedOnlyFieldListFilter), *super().get_list_filter(request))

    def has_add_permission(self, request):
        return False  # stores add their own rows, on their own site
