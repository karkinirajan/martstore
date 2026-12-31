from django.contrib import admin

from martsummit.admin import AcrossStoresAdmin

from .models import Branch, Coupon, DeliveryArea, Order, OrderEvent, OrderItem, PointsEntry


@admin.register(Branch)
class BranchAdmin(AcrossStoresAdmin):
    list_display = ("name", "address", "city", "hours", "phone", "is_active")


@admin.register(DeliveryArea)
class DeliveryAreaAdmin(AcrossStoresAdmin):
    list_display = ("name", "fee", "free_over", "is_active")
    list_editable = ("fee", "free_over", "is_active")


@admin.register(Coupon)
class CouponAdmin(AcrossStoresAdmin):
    list_display = ("code", "description", "kind", "value", "min_spend", "ends_at", "is_active")


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class OrderItemInline(ReadOnlyInline):
    model = OrderItem
    fields = ("name", "unit_size", "price", "quantity")


class OrderEventInline(ReadOnlyInline):
    model = OrderEvent
    fields = readonly_fields = ("status", "created_at", "by")


@admin.register(Order)
class OrderAdmin(AcrossStoresAdmin):
    """Contact details only: status, stock and points change together on the staff orders page."""

    list_display = ("number", "name", "status", "method", "total", "created_at")
    list_filter = ("status", "method", "payment")
    search_fields = ("number", "name", "phone")
    inlines = [OrderItemInline, OrderEventInline]
    readonly_fields = (
        *("number", "user", "status", "method", "goods_total", "coupon_code", "coupon_discount"),
        *("points_used", "delivery_fee", "total", "created_at", "area", "branch"),
    )

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PointsEntry)
class PointsEntryAdmin(AcrossStoresAdmin):
    list_display = ("user", "points", "reason", "order", "created_at")
    readonly_fields = ("user", "order")
