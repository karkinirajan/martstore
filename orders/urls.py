from django.urls import path

from . import views

urlpatterns = [
    path("cart/", views.cart_page, name="cart"),
    path("cart/coupon/", views.coupon, name="coupon"),
    path("cart/<int:id>/", views.cart_set, name="cart_set"),
    path("checkout/", views.checkout, name="checkout"),
    path("orders/", views.my_orders, name="my_orders"),
    path("orders/track/", views.track, name="track"),
    path("orders/<str:number>/", views.order_page, name="order"),
    path("orders/<str:number>/cancel/", views.order_cancel, name="order_cancel"),
    path("orders/<str:number>/again/", views.order_again, name="order_again"),
    path("staff/orders/", views.staff_orders, name="staff_orders"),
    path("staff/orders/<str:number>/", views.staff_order_move, name="staff_order_move"),
]
