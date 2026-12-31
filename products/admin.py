from django.contrib import admin

from martsummit.admin import AcrossStoresAdmin

from .models import Brand, Category, Department, Product, Review


@admin.register(Department)
class DepartmentAdmin(AcrossStoresAdmin):
    list_display = ("aisle", "name", "name_ne", "color")
    list_display_links = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Category)
class CategoryAdmin(AcrossStoresAdmin):
    list_display = ("name", "name_ne", "department", "position")
    search_fields = ("name", "keywords")
    readonly_fields = ("department",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Brand)
class BrandAdmin(AcrossStoresAdmin):
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Product)
class ProductAdmin(AcrossStoresAdmin):
    list_display = ("name", "unit_size", "p_sku", "price", "mrp", "quantity", "is_active")
    list_editable = ("price", "mrp", "quantity", "is_active")
    list_filter = ("is_active", "is_featured")
    list_select_related = ("category__department",)
    search_fields = ("name", "p_sku", "description", "location", "action", "brand__name")
    readonly_fields = ("brand", "category", "date_created", "updated_at")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("product", "user", "rating", "created_at")
    list_filter = ("rating",)
    readonly_fields = ("product", "user")
