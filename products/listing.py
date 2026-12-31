"""Filtering, sorting and paging shared by every page that shows a wall of products."""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.core.paginator import Page, Paginator
from django.db.models import Case, Count, F, IntegerField, Value, When

from .models import Brand

PER_PAGE = 24
SORTS = {
    "": ("Our picks", ["-is_featured", "category__position", "name", "price"]),
    "price": ("Price, low to high", ["price", "name"]),
    "-price": ("Price, high to low", ["-price", "name"]),
    "saving": ("Biggest saving", ["-saved", "name"]),
    "new": ("Newest", ["-date_created", "-id"]),
    "name": ("Name, A to Z", ["name", "price"]),
}


@dataclass
class Listing:
    page: Page
    sort: str
    brands: list
    chosen_brands: set
    low: Decimal | None
    high: Decimal | None
    offers_only: bool
    in_stock_only: bool
    sorts: list = field(default_factory=lambda: [(key, label) for key, (label, _) in SORTS.items()])

    @property
    def total(self):
        return self.page.paginator.count

    @property
    def filter_count(self):
        return (
            len(self.chosen_brands)
            + (self.low is not None or self.high is not None)
            + self.offers_only
            + self.in_stock_only
        )

    @property
    def page_numbers(self):
        return self.page.paginator.get_elided_page_range(self.page.number, on_each_side=1)


def _rupees(text):
    try:
        amount = Decimal(text)
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and 0 <= amount < 10**8 else None


def build(params, products, text=""):
    """Apply the query string to ``products``. Unknown or bad values are ignored."""
    if text:
        products = products.search(text)
    chosen = set(params.getlist("brand"))
    # Counted before the brand filter so the shopper can add a second brand.
    brands = list(
        Brand.objects.filter(products__in=products)
        .annotate(count=Count("products"))
        .order_by("-count", "name")[:14]
    )
    # Keep a ticked brand visible even when it is outside the top ones.
    brands += Brand.objects.filter(slug__in=chosen).exclude(pk__in=[b.pk for b in brands])

    low, high = _rupees(params.get("min", "")), _rupees(params.get("max", ""))
    offers_only, in_stock_only = params.get("offer") == "1", params.get("stock") == "1"
    if chosen:
        products = products.filter(brand__slug__in=chosen)
    if low is not None:
        products = products.filter(price__gte=low)
    if high is not None:
        products = products.filter(price__lte=high)
    if offers_only:
        products = products.discounted()
    if in_stock_only:
        products = products.filter(quantity__gt=0)

    sort = params.get("sort", "")
    sort = sort if sort in SORTS else ""
    order = list(SORTS[sort][1])
    if sort == "saving":
        products = products.annotate(saved=F("mrp") - F("price"))
    if text and not sort:
        # A product whose own name holds the search text beats one found through its category.
        products = products.annotate(
            miss=Case(
                When(name__istartswith=text, then=Value(0)),
                When(name__icontains=text, then=Value(1)),
                default=Value(2),
                output_field=IntegerField(),
            )
        )
        order = ["miss", *order]
    paginator = Paginator(products.for_cards().order_by(*order, "id"), PER_PAGE)
    return Listing(
        page=paginator.get_page(params.get("page")),
        sort=sort,
        brands=brands,
        chosen_brands=chosen,
        low=low,
        high=high,
        offers_only=offers_only,
        in_stock_only=in_stock_only,
    )
