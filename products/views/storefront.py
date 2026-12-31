import json
from operator import attrgetter

from django.db.models import Avg, Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.templatetags.static import static
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_safe

from orders.models import Branch, Coupon, DeliveryArea
from products import listing
from products.forms import ReviewForm
from products.models import Category, Department, Product
from products.templatetags.store import rupees

# Shelves on the home page: heading, and the category slugs they draw from.
HOME_SHELVES = [
    ("Fresh today", ["vegetables", "saag-herbs", "fresh-fruits"]),
    ("For the dal bhat", ["rice", "dal-pulses", "ghee", "ground-spices"]),
    ("Chiya time", ["tea", "biscuits-cookies", "namkeen-dalmoth"]),
]
SHELF_LENGTH = 12


def _shelf(slugs):
    """An even mix from each category, one product of each kind before repeating."""
    picks = [
        list(
            Product.objects.on_sale_floor()
            .for_cards()
            .filter(category__slug=slug, quantity__gt=0)
            .order_by("-is_featured", "-mrp", "id")[: SHELF_LENGTH * 2]
        )
        for slug in slugs
    ]
    shelf, seen = [], set()
    for index in range(SHELF_LENGTH * 2):
        for products in picks:
            if index < len(products):
                product = products[index]
                look = (product.art, product.art_color, product.brand_id)
                if look not in seen:
                    seen.add(look)
                    shelf.append(product)
    return shelf[:SHELF_LENGTH]


def _one_per(products, attribute):
    """The first product for each value of ``attribute``, so one aisle cannot fill a shelf."""
    first = {}
    for product in products:
        first.setdefault(attrgetter(attribute)(product), product)
    return list(first.values())


@require_safe
def index(request):
    offers = list(
        Product.objects.on_sale_floor()
        .discounted()
        .for_cards()
        .filter(quantity__gt=0, mrp__lte=2000)
        .order_by("-is_featured", "-date_created")[:60]
    )
    hero = _one_per(offers, "category.department_id")[:4]
    more = _one_per([p for p in offers if p not in hero], "category_id")[:SHELF_LENGTH]
    shelves = [
        {
            "title": title,
            "products": products,
            "link": Category.objects.select_related("department").get(slug=slugs[0]).department,
        }
        for title, slugs in HOME_SHELVES
        if (products := _shelf(slugs))
    ]
    return render(
        request,
        "store/home.html",
        {
            "hero_products": hero,
            "offers": more,
            "shelves": shelves,
            "areas": DeliveryArea.objects.filter(is_active=True),
            "branches": Branch.objects.filter(is_active=True),
        },
    )


@require_safe
def departments(request):
    return render(request, "store/departments.html")


def _listing_page(request, products, *, text="", **context):
    context["listing"] = listing.build(request.GET, products, text)
    return render(request, "store/listing.html", context)


@require_safe
def department(request, slug):
    aisle = get_object_or_404(Department.objects.prefetch_related("categories"), slug=slug)
    products = Product.objects.on_sale_floor().filter(category__department=aisle)
    return _listing_page(request, products, title=aisle.name, department=aisle)


@require_safe
def category(request, department_slug, slug):
    shelf = get_object_or_404(
        Category.objects.select_related("department"), slug=slug, department__slug=department_slug
    )
    products = Product.objects.on_sale_floor().filter(category=shelf)
    return _listing_page(
        request, products, title=shelf.name, department=shelf.department, category=shelf
    )


@require_safe
def search(request):
    text = request.GET.get("q", "").strip()[:80]
    title = f"Results for “{text}”" if text else "All products"
    return _listing_page(
        request, Product.objects.on_sale_floor(), text=text, title=title, search_text=text
    )


@require_safe
def offers(request):
    return _listing_page(
        request,
        Product.objects.on_sale_floor().discounted(),
        title="Offers",
        is_offers=True,
        coupons=Coupon.running(),
    )


@require_safe
def suggest(request):
    """Type-ahead for the search box."""
    text = request.GET.get("q", "").strip()[:80]
    if len(text) < 2:
        return JsonResponse({"products": [], "categories": []})
    matches = listing.build(request.GET, Product.objects.on_sale_floor(), text).page
    found = _one_per(matches, "name")[:6]
    sprite = static("img/packs.svg")
    return JsonResponse(
        {
            "products": [
                {
                    "name": p.name,
                    "size": p.unit_size,
                    "price": rupees(p.price),
                    "url": p.get_absolute_url(),
                    "art": f"{sprite}#{p.art}",
                    "colors": [p.art_color, p.art_accent],
                }
                for p in found
            ],
            "categories": [
                {"name": c.name, "url": c.get_absolute_url()}
                for c in Category.objects.select_related("department").filter(name__icontains=text)[
                    :3
                ]
            ],
        }
    )


def _structured_data(request, item, rating):
    """schema.org data for search engines, safe to print inside a script element."""
    data = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": f"{item.name}, {item.unit_size}",
        "sku": item.p_sku,
        "description": item.description,
        "offers": {
            "@type": "Offer",
            "url": request.build_absolute_uri(item.get_absolute_url()),
            "priceCurrency": "NPR",
            "price": str(item.price),
            "availability": f"https://schema.org/{'InStock' if item.in_stock else 'OutOfStock'}",
        },
    }
    if item.brand:
        data["brand"] = {"@type": "Brand", "name": item.brand.name}
    if rating["count"]:
        data["aggregateRating"] = {
            "@type": "AggregateRating",
            "ratingValue": round(rating["average"], 1),
            "reviewCount": rating["count"],
        }
    text = json.dumps(data, ensure_ascii=False)
    # Escaped so that no product text can close the script element.
    for character in "<>&":
        text = text.replace(character, f"\\u{ord(character):04x}")
    return mark_safe(text)  # noqa: S308


@require_safe
def product(request, slug):
    item = get_object_or_404(Product.objects.on_sale_floor().for_cards(), slug=slug)
    on_floor = Product.objects.on_sale_floor().for_cards()
    # The same thing in another size, then other things from the same shelf.
    sizes = on_floor.filter(name=item.name, category=item.category).order_by("price")
    related = (
        on_floor.filter(category=item.category)
        .exclude(name=item.name)
        .order_by("-is_featured", "name")[:SHELF_LENGTH]
    )
    rating = item.reviews.aggregate(average=Avg("rating"), count=Count("id"))
    mine = None
    if request.user.is_authenticated:
        mine = item.reviews.filter(user=request.user).first()
    return render(
        request,
        "store/product.html",
        {
            "product": item,
            "sizes": sizes,
            "related": related,
            "rating": rating,
            "structured_data": _structured_data(request, item, rating),
            "reviews": item.reviews.select_related("user")[:20],
            "review_form": ReviewForm(instance=mine) if can_review(request.user, item) else None,
            "my_review": mine,
        },
    )


def can_review(user, item):
    """Only people who bought the product and received it."""
    return (
        user.is_authenticated
        and item.order_items.filter(order__user=user, order__status="completed").exists()
    )


@require_safe
def about(request):
    return render(request, "about.html")


@require_safe
def stores(request):
    branches = list(Branch.objects.filter(is_active=True))
    return render(
        request,
        "store/stores.html",
        {
            "branches": branches,
            "has_phones": any(branch.phone for branch in branches),
            "areas": DeliveryArea.objects.filter(is_active=True),
        },
    )
