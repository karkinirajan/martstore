from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST, require_safe

from products import importing
from products.forms import ProductForm
from products.models import LOW_STOCK_AT, Category, Department, Product
from stores.access import role_required
from stores.limits import room_for_products
from stores.models import Role

STOCK_VIEWS = {
    "low": Q(quantity__gt=0, quantity__lte=LOW_STOCK_AT),
    "out": Q(quantity__lte=0),
    "hidden": Q(is_active=False) | Q(price__lte=0) | Q(category=None),
}


@role_required(Role.STAFF)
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


@role_required(Role.MANAGER)
def addnew(request):
    if room_for_products(request.store) == 0:
        messages.error(request, "Your plan's product limit is reached. Change plan to add more.")
        return redirect("inventory")
    form = ProductForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        product = form.save()
        messages.success(request, f"{product} added.")
        return redirect("inventory")
    return _editor(request, form, "Add product", "Add product")


@role_required(Role.MANAGER)
def edit(request, id):
    product = get_object_or_404(Product, pk=id)
    return _editor(request, ProductForm(instance=product), "Edit product", "Save changes")


@role_required(Role.MANAGER)
def update(request, id):
    product = get_object_or_404(Product, pk=id)
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"{product} saved.")
        return redirect("inventory")
    return _editor(request, form, "Edit product", "Save changes")


@role_required(Role.MANAGER)
@require_POST
def destroy(request, id):
    product = get_object_or_404(Product, pk=id)
    product.delete()
    messages.success(request, f"{product} deleted.")
    return redirect("inventory")


@role_required(Role.MANAGER)
def import_file(request):
    problems = []
    if request.method == "POST":
        file = request.FILES.get("file")
        if file is None:
            problems = ["Choose a CSV file first."]
        else:
            try:
                added, changed = importing.import_products(
                    request.store, file.read(importing.MAX_BYTES + 1)
                )
            except importing.ImportProblems as error:
                problems = error.args[0]
            else:
                messages.success(request, f"{added} products added and {changed} updated.")
                return redirect("inventory")
    return render(
        request,
        "staff/import.html",
        {"problems": problems, "columns": importing.COLUMNS, "categories": Category.objects.all()},
    )


@require_safe
@role_required(Role.MANAGER)
def export_file(request):
    response = HttpResponse(importing.export_products(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{request.store.slug}-products.csv"'
    return response
