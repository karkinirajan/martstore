from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .models import CustomDomain, Membership, Plan, Store


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = (
        *("name", "monthly_price", "yearly_price", "max_products", "max_team"),
        *("custom_domain", "is_active"),
    )
    prepopulated_fields = {"slug": ("name",)}


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    raw_id_fields = ("user",)


class CustomDomainInline(admin.TabularInline):
    model = CustomDomain
    extra = 0
    readonly_fields = ("token",)


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "slug",
        "city",
        "country",
        "plan",
        "paid_until",
        "live",
        "is_suspended",
        "office",
    )
    list_filter = ("is_suspended", "is_complimentary", "plan", "country")
    search_fields = ("name", "slug", "city", "email", "domains__name")
    inlines = [MembershipInline, CustomDomainInline]
    readonly_fields = ("created_at",)

    @admin.display(boolean=True, description="open")
    def live(self, store):
        return store.is_live

    @admin.display(description="back office")
    def office(self, store):
        return format_html('<a href="{}">Enter</a>', reverse("open_my_store", args=[store.slug]))
