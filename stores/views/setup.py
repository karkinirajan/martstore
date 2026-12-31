"""List, add, change and delete screens for the rows a manager keeps: one set for all of them."""

from dataclasses import dataclass

from django import forms
from django.contrib import messages
from django.db.models import ProtectedError
from django.forms import modelform_factory
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from orders.models import Branch, Coupon, DeliveryArea
from products.models import Brand, Category, Department
from stores.access import role_required
from stores.forms import StoreModelForm
from stores.models import Role


class SetupForm(StoreModelForm):
    """Fills the slug from the name, and offers only this store's rows in its lists."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "department" in self.fields:
            self.fields["department"].queryset = Department.objects.all()

    def _get_validation_exclusions(self):
        return super()._get_validation_exclusions() - {"slug"}  # clean() below sets it

    def clean(self):
        data = super().clean()
        row, name = self.instance, data.get("name")
        # The slug is the page's address, so renaming a department later keeps it.
        if name and hasattr(row, "slug") and not row.slug:
            row.slug = slugify(name)[:90]
            if not row.slug:
                self.add_error("name", "Use at least one English letter or digit in the name.")
        return data

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


@dataclass(frozen=True)
class Screen:
    model: type
    title: str
    one: str
    fields: tuple
    columns: tuple
    note: str = ""


COLOUR = forms.TextInput(attrs={"type": "color"})
WHEN = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")
SCREENS = {
    "departments": Screen(
        Department,
        "Departments",
        "department",
        ("name", "name_ne", "tagline", "aisle", "color"),
        ("aisle", "name", "name_ne"),
        "Departments with nothing on sale are left out of search engines.",
    ),
    "categories": Screen(
        Category,
        "Categories",
        "category",
        ("department", "name", "name_ne", "keywords", "position"),
        ("name", "name_ne", "department"),
    ),
    "brands": Screen(Brand, "Brands", "brand", ("name",), ("name",)),
    "areas": Screen(
        DeliveryArea,
        "Delivery areas",
        "delivery area",
        ("name", "fee", "free_over", "is_active"),
        ("name", "fee", "free_over", "is_active"),
        "Customers can only choose home delivery to an area listed here.",
    ),
    "branches": Screen(
        Branch,
        "Branches",
        "branch",
        ("name", "address", "city", "hours", "phone", "is_active"),
        ("name", "address", "city", "is_active"),
        "Customers can collect orders from any branch listed here.",
    ),
    "coupons": Screen(
        Coupon,
        "Coupons",
        "coupon",
        (
            *("code", "description", "kind", "value", "min_spend", "max_discount"),
            *("starts_at", "ends_at", "is_active"),
        ),
        ("code", "description", "ends_at", "is_active"),
    ),
}


def _screen(kind):
    if kind not in SCREENS:
        raise Http404
    return SCREENS[kind]


def _form(screen):
    widgets = {"color": COLOUR, "starts_at": WHEN, "ends_at": WHEN}
    return modelform_factory(
        screen.model,
        form=SetupForm,
        fields=screen.fields,
        widgets={name: widget for name, widget in widgets.items() if name in screen.fields},
    )


@role_required(Role.MANAGER)
def setup_list(request, kind):
    screen = _screen(kind)
    rows = screen.model.objects.all()
    if screen.model is Category:
        rows = rows.select_related("department")
    heads = [screen.model._meta.get_field(name).verbose_name for name in screen.columns]
    table = [(row, [getattr(row, name) for name in screen.columns]) for row in rows]
    return render(
        request,
        "staff/setup_list.html",
        {
            "screen": screen,
            "screens": [(key, other.title) for key, other in SCREENS.items()],
            "kind": kind,
            "heads": heads,
            "table": table,
        },
    )


@role_required(Role.MANAGER)
def setup_edit(request, kind, id=None):
    screen = _screen(kind)
    row = get_object_or_404(screen.model, pk=id) if id else None
    form = _form(screen)(request.POST or None, instance=row)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        messages.success(request, f"{saved} saved.")
        return redirect("setup_list", kind)
    return render(
        request, "staff/setup_form.html", {"screen": screen, "kind": kind, "form": form, "row": row}
    )


@require_POST
@role_required(Role.MANAGER)
def setup_delete(request, kind, id):
    row = get_object_or_404(_screen(kind).model, pk=id)
    try:
        row.delete()
        messages.success(request, f"{row} deleted.")
    except ProtectedError:
        messages.error(request, f"{row} is still in use, so it cannot be deleted. Switch it off.")
    return redirect("setup_list", kind)
