from django.urls import path

from .views import account, inventory, storefront

urlpatterns = [
    # Shop
    path("", storefront.index, name="index"),
    path("departments/", storefront.departments, name="departments"),
    path("shop/", storefront.search, name="search"),
    path("shop/suggest/", storefront.suggest, name="suggest"),
    path("shop/<slug:slug>/", storefront.department, name="department"),
    path("shop/<slug:department_slug>/<slug:slug>/", storefront.category, name="category"),
    path("offers/", storefront.offers, name="offers"),
    path("product/<slug:slug>/", storefront.product, name="product"),
    path("stores/", storefront.stores, name="stores"),
    path("about/", storefront.about, name="about"),
    # Shopper's own things
    path("wishlist/", account.wishlist, name="wishlist"),
    path("wishlist/<int:id>/", account.wishlist_toggle, name="wishlist_toggle"),
    path("review/<int:id>/", account.review, name="review"),
    # Staff
    path("inventory/", inventory.inventory, name="inventory"),
    path("addnew/", inventory.addnew, name="product_add"),
    path("edit/<int:id>/", inventory.edit, name="product_edit"),
    path("update/<int:id>/", inventory.update, name="product_update"),
    path("delete/<int:id>/", inventory.destroy, name="product_delete"),
]
