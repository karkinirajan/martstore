from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from products.forms import ReviewForm
from products.models import Product, WishlistItem
from products.redirects import back_to, wants_json

from .storefront import can_review


@login_required
def wishlist(request):
    products = (
        Product.objects.on_sale_floor()
        .for_cards()
        .filter(wishlisted_by__user=request.user)
        .order_by("-wishlisted_by__created_at")
    )
    return render(request, "store/wishlist.html", {"products": products})


@require_POST
def wishlist_toggle(request, id):
    product = get_object_or_404(Product.objects.on_sale_floor(), pk=id)
    if not request.user.is_authenticated:
        if wants_json(request):
            return JsonResponse({"error": "Log in to save items to your list."}, status=401)
        messages.info(request, "Log in to save items to your list.")
        return redirect("login")
    item, created = WishlistItem.objects.get_or_create(user=request.user, product=product)
    if not created:
        item.delete()
    message = f"{product.name} {'saved to' if created else 'removed from'} your list."
    if wants_json(request):
        return JsonResponse({"saved": created, "message": message})
    messages.success(request, message)
    return back_to(request, product.get_absolute_url())


@login_required
@require_POST
def review(request, id):
    product = get_object_or_404(Product.objects.on_sale_floor(), pk=id)
    if not can_review(request.user, product):
        messages.error(request, "You can review a product after your order of it is completed.")
        return redirect(product)
    mine = product.reviews.filter(user=request.user).first()
    form = ReviewForm(request.POST, instance=mine)
    if form.is_valid():
        form.instance.user, form.instance.product = request.user, product
        form.save()
        messages.success(request, "Review saved.")
    else:
        messages.error(request, "Choose a rating from 1 to 5 stars.")
    return redirect(product)
