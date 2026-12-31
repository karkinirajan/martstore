from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import user_passes_test
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from products.forms import ProductForm
from products.models import LOW_STOCK_AT, Department, Product

STOCK_VIEWS = {
    "low": Q(quantity__gt=0, quantity__lte=LOW_STOCK_AT),
    "out": Q(quantity__lte=0),
    "hidden": Q(is_active=False) | Q(price__lte=0) | Q(category=None),
}


def is_superuser(user):
    return user.is_authenticated and user.is_superuser


@staff_member_required(login_url="login")
def inventory(request):
    """The stock register: totals for the whole store, rows for the current search."""
    everything = Product.objects.all()
    totals = everything.aggregate(
        products=Count("id"),
        units=Sum("quantity"),
        low=Count("id", filter=STOCK_VIEWS["low"]),
        out=Count("id", filter=STOCK_VIEWS["out"]),
    )
    rows = everything.for_cards()
    text = request.GET.get("q", "").strip()[:80]
    view = request.GET.get("view", "")
    aisle = request.GET.get("aisle", "")
    if text:
        rows = rows.search(text) | rows.filter(p_sku__icontains=text)
    if view in STOCK_VIEWS:
        rows = rows.filter(STOCK_VIEWS[view])
    if aisle.isdecimal():
        rows = rows.filter(category__department__aisle=aisle[:4])
    page = Paginator(rows, 50).get_page(request.GET.get("page"))
    return render(
        request,
        "staff/inventory.html",
        {
            "products": page.object_list,
            "page": page,
            "page_numbers": page.paginator.get_elided_page_range(page.number, on_each_side=1),
            "product_count": totals["products"],
            "total_units": totals["units"] or 0,
            "low_count": totals["low"],
            "out_count": totals["out"],
            "search_text": text,
            "stock_view": view,
            "chosen_aisle": aisle,
            "departments": Department.objects.all(),
        },
    )


def _editor(request, form, title, submit_label):
    return render(
        request,
        "staff/product_form.html",
        {"form": form, "page_title": title, "submit_label": submit_label},
    )


@user_passes_test(is_superuser)
def addnew(request):
    form = ProductForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        product = form.save()
        messages.success(request, f"{product} added.")
        return redirect("inventory")
    return _editor(request, form, "Add product", "Add product")


@user_passes_test(is_superuser)
def edit(request, id):
    product = get_object_or_404(Product, pk=id)
    return _editor(request, ProductForm(instance=product), "Edit product", "Save changes")


@user_passes_test(is_superuser)
def update(request, id):
    product = get_object_or_404(Product, pk=id)
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{product} saved.")
        return redirect("inventory")
    return _editor(request, form, "Edit product", "Save changes")


@user_passes_test(is_superuser)
@require_POST
def destroy(request, id):
    product = get_object_or_404(Product, pk=id)
    product.delete()
    messages.success(request, f"{product} deleted.")
    return redirect("inventory")
