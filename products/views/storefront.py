from operator import attrgetter

from django.db.models import Avg, Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.http import require_safe

from orders.models import Branch, Coupon, DeliveryArea
from products import listing
from products.forms import ReviewForm
from products.models import Category, Department, Product
from products.templatetags.store import money
from stores import seo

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
        {"title": title, "products": products, "link": products[0].category.department}
        for title, slugs in HOME_SHELVES
        if (products := _shelf(slugs))
    ]
    store = request.store
    branches = list(Branch.objects.filter(is_active=True))
    return render(
        request,
        "store/home.html",
        {
            "hero_products": hero,
            "offers": more,
            "shelves": shelves,
            "areas": DeliveryArea.objects.filter(is_active=True),
            "branches": branches,
            "newest": [] if offers or shelves else Product.objects.on_sale_floor().for_cards()[:24],
            "meta": _meta(
                request,
                store.meta_title or f"{store.name}: online grocery store in {store.city}",
                store.meta_description
                or f"Shop groceries and household goods online from {store.name} in {store.city}. "
                "Home delivery or store pickup, and you pay when you receive your order.",
            ),
            "structured": [
                seo.as_script(seo.store_data(store, branches)),
                seo.as_script(seo.structured("WebSite", name=store.name, url=store.base_url + "/")),
            ],
        },
    )


@require_safe
def departments(request):
    store = request.store
    meta = _meta(
        request,
        f"All departments | {store.name}",
        f"Every department and category at {store.name}, {store.city}: fresh food, staples, "
        "snacks, household goods and more.",
    )
    return render(request, "store/departments.html", {"meta": meta})


def _listing_page(request, products, *, text="", about="", trail=(), **context):
    store, shown = request.store, listing.build(request.GET, products, text)
    page = f", page {shown.page.number}" if shown.page.number > 1 else ""
    context |= {
        "listing": shown,
        # Asking for a page past the end shows the last one, so its number comes from the list.
        "canonical": seo.canonical(request, shown.page.number),
        "meta": _meta(request, f"{context['title']}{page} | {store.name}", about),
        "structured": [seo.as_script(seo.breadcrumbs(request, trail))] if trail else [],
        "is_private_page": seo.is_private(request) or not shown.total,
    }
    return render(request, "store/listing.html", context)


@require_safe
def department(request, slug):
    aisle = get_object_or_404(Department.objects.prefetch_related("categories"), slug=slug)
    products = Product.objects.on_sale_floor().filter(category__department=aisle)
    return _listing_page(
        request,
        products,
        title=aisle.name,
        department=aisle,
        about=f"Shop {aisle.name.lower()} online at {request.store.name}, {request.store.city}. "
        f"{aisle.tagline}. Home delivery or store pickup.",
        trail=[("Departments", reverse("departments")), (aisle.name, aisle.get_absolute_url())],
    )


@require_safe
def category(request, department_slug, slug):
    shelf = get_object_or_404(
        Category.objects.select_related("department"), slug=slug, department__slug=department_slug
    )
    products = Product.objects.on_sale_floor().filter(category=shelf)
    return _listing_page(
        request,
        products,
        title=shelf.name,
        department=shelf.department,
        category=shelf,
        about=f"Buy {shelf.name.lower()}{f' ({shelf.name_ne})' if shelf.name_ne else ''} online at "
        f"{request.store.name}, {request.store.city}. See prices and sizes, then choose home "
        "delivery or store pickup.",
        trail=_trail(shelf),
    )


def _trail(category, *more):
    return [
        ("Departments", reverse("departments")),
        (category.department.name, category.department.get_absolute_url()),
        (category.name, category.get_absolute_url()),
        *more,
    ]


@require_safe
def search(request):
    text = request.GET.get("q", "").strip()[:80]
    title = f"Results for “{text}”" if text else "All products"
    return _listing_page(
        request,
        Product.objects.on_sale_floor(),
        text=text,
        title=title,
        search_text=text,
        about=f"Every product on sale at {request.store.name}, {request.store.city}, with prices.",
    )


@require_safe
def offers(request):
    return _listing_page(
        request,
        Product.objects.on_sale_floor().discounted(),
        title="Offers",
        is_offers=True,
        coupons=Coupon.running(),
        about=f"Today's offers and coupon codes at {request.store.name}, {request.store.city}.",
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
                    "price": money(p.price),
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


def _product_data(request, item, rating):
    """schema.org data that lets Google show the price and stock."""
    base = seo.base_url(request)
    stock = "InStock" if item.in_stock else "OutOfStock"
    return seo.structured(
        "Product",
        name=_full_name(item),
        sku=item.p_sku,
        description=item.description,
        image=base + item.image.url if item.image else None,
        category=item.category.name,
        brand={"@type": "Brand", "name": item.brand.name} if item.brand else None,
        offers={
            "@type": "Offer",
            "url": base + item.get_absolute_url(),
            "priceCurrency": request.store.currency,
            "price": str(item.price),
            "availability": f"https://schema.org/{stock}",
            "itemCondition": "https://schema.org/NewCondition",
            "seller": {"@id": f"{base}/#store"},
        },
        aggregateRating={
            "@type": "AggregateRating",
            "ratingValue": round(rating["average"], 1),
            "reviewCount": rating["count"],
        }
        if rating["count"]
        else None,
    )


def _full_name(item):
    return f"{item.name}, {item.unit_size}" if item.unit_size else item.name


def _meta(request, title, description, image=None):
    """The title, description and picture for search results and shared links."""
    return {
        "title": title,
        "description": seo.clip(description),
        "image": seo.share_image(request, image),
    }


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
            "structured": [
                seo.as_script(_product_data(request, item, rating)),
                seo.as_script(
                    seo.breadcrumbs(
                        request, _trail(item.category, (item.name, item.get_absolute_url()))
                    )
                ),
            ],
            "meta": _meta(
                request,
                f"{_full_name(item)} | {request.store.name}",
                f"{_full_name(item)} for {money(item.price)} at {request.store.name}, "
                f"{request.store.city}. {item.description}",
                item.image.url if item.image else None,
            ),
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
    store = request.store
    meta = _meta(
        request,
        f"About {store.name}",
        store.about or f"How ordering, delivery, pickup and club points work at {store.name}.",
    )
    return render(request, "about.html", {"meta": meta})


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
            "meta": _meta(
                request,
                f"Branches and delivery areas | {request.store.name}",
                f"Where {request.store.name} delivers, what delivery costs, and the branches "
                "where you can collect your order.",
            ),
            "structured": [seo.as_script(seo.store_data(request.store, branches))],
        },
    )
