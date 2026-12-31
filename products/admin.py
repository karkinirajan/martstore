from django.contrib import admin

from .models import Brand, Category, Department, Product, Review


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("aisle", "name", "name_ne", "color")
    list_display_links = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "name_ne", "department", "position")
    list_filter = ("department",)
    search_fields = ("name", "keywords")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "unit_size", "p_sku", "price", "mrp", "quantity", "is_active")
    list_editable = ("price", "mrp", "quantity", "is_active")
    list_filter = ("is_active", "is_featured", "category__department")
    list_select_related = ("category__department",)
    search_fields = ("name", "p_sku", "description", "location", "action", "brand__name")
    autocomplete_fields = ("brand", "category")
    readonly_fields = ("date_created",)


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("product", "user", "rating", "created_at")
    list_filter = ("rating",)
    raw_id_fields = ("product", "user")
