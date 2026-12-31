from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from orders.models import Branch, Coupon, DeliveryArea
from products.catalogue import parser
from products.models import Brand, Product
from stores.models import Store
from stores.scoping import use_store
from stores.services import stock_shelves

BRANCHES = [
    ("Baneshwor", "New Baneshwor", "Kathmandu"),
    ("Lazimpat", "Lazimpat Road", "Kathmandu"),
    ("Kumaripati", "Kumaripati", "Lalitpur"),
    ("Suryabinayak", "Araniko Highway", "Bhaktapur"),
    ("Lakeside", "Lakeside Road", "Pokhara"),
    ("Butwal", "Milan Chowk", "Butwal"),
]
AREAS = [
    ("Kathmandu", 100, 2000),
    ("Lalitpur", 100, 2000),
    ("Bhaktapur", 120, 2500),
    ("Kirtipur and Chandragiri", 130, 2500),
    ("Pokhara", 120, 2500),
    ("Butwal and Bhairahawa", 130, 2500),
]
COUPONS = [
    ("NAMASTE100", "Rs. 100 off when you spend Rs. 1,000", Coupon.Kind.FLAT, 100, 1000, None),
    ("TAJA10", "10% off from Rs. 1,500, up to Rs. 300", Coupon.Kind.PERCENT, 10, 1500, 300),
    ("GHAR500", "Rs. 500 off a big shop of Rs. 7,500", Coupon.Kind.FLAT, 500, 7500, None),
]
# Percent off for one product in five; everything else sells at its printed price.
OFFERS = [5, 8, 10, 12, 15, 20, 25]


def sample_price(mrp, number):
    """About one product in five is on offer, always the same ones."""
    if number % 5:
        return Decimal(mrp)
    percent = OFFERS[number // 5 % len(OFFERS)]
    return Decimal(max(1, round(mrp * (100 - percent) / 100)))


def sample_stock(number):
    """Mostly well stocked, with a few low and sold-out shelves so those states are visible."""
    roll = number // 7 % 100
    if roll < 2:
        return 0
    if roll < 8:
        return 1 + number % 9
    return 20 + number % 180


class Command(BaseCommand):
    help = (
        "Fill a demonstration store with 2,000 products in 18 aisles at sample prices, plus "
        "branches, delivery areas and coupons. Creates the store if it does not exist. Safe to "
        "run again: anything already there is left alone unless --refresh is given."
    )

    def add_arguments(self, parser):
        parser.add_argument("--store", default="demo", help="The store's web address (slug).")
        parser.add_argument("--name", default="Demo Mart", help="Its name, if it is created.")
        parser.add_argument(
            "--refresh",
            action="store_true",
            help="Also reset names, prices, stock and drawings of seeded products to the files.",
        )

    @transaction.atomic
    def handle(self, *args, store="demo", name="Demo Mart", refresh=False, **options):
        shop, _ = Store.objects.get_or_create(
            slug=store, defaults={"name": name, "city": "Kathmandu", "is_complimentary": True}
        )
        with use_store(shop):
            self._fill(shop, refresh)

    def _fill(self, shop, refresh):
        aisles = parser.load()
        brands = self._brands(aisles)
        categories = stock_shelves(aisles)
        rows = [
            product
            for aisle in aisles
            for shelf in aisle.shelves
            for product in self._products(aisle, categories[shelf.name], shelf, brands)
        ]
        # Spread "date added" out so "Newest" does not list one aisle after another.
        existing = {p.slug: p for p in Product.objects.filter(slug__in=[r.slug for r in rows])}
        new = [row for row in rows if row.slug not in existing]
        Product.objects.bulk_create(new, batch_size=500)
        now = timezone.now()
        for row in new:
            row.date_created = now - timedelta(minutes=parser.stable_number(row.slug) % 80_000)
        Product.objects.bulk_update(new, ["date_created"], batch_size=200)

        refreshed = 0
        if refresh and existing:
            for row in rows:
                if row.slug in existing:
                    row.pk = existing[row.slug].pk
                    refreshed += 1
            Product.objects.bulk_update(
                [row for row in rows if row.slug in existing],
                [
                    *("p_sku", "name", "brand", "category", "variant", "unit_size"),
                    *("description", "price", "mrp", "quantity", "location", "action"),
                    *("is_featured", "art", "art_color", "art_accent"),
                ],
                batch_size=200,
            )
        self._shop_setup(shop)
        self.stdout.write(
            self.style.SUCCESS(
                f"{len(new)} products added, {refreshed} refreshed, "
                f"{len(existing) - refreshed} left as they were. "
                f"{shop.name} now has {Product.objects.count()} products."
            )
        )

    def _brands(self, aisles):
        names = {i.brand for a in aisles for s in a.shelves for i in s.items if i.brand}
        Brand.objects.bulk_create(
            [Brand(name=name, slug=slugify(name)) for name in sorted(names)], ignore_conflicts=True
        )
        return {brand.name: brand for brand in Brand.objects.filter(name__in=names)}

    def _products(self, aisle, category, shelf, brands):
        for item in shelf.items:
            slug = slugify(f"{item.full_name} {item.size}")
            number = parser.stable_number(slug)
            yield Product(
                p_sku=f"MS{aisle.number:02d}-{number % 1_000_000:06d}",
                name=item.full_name,
                slug=slug,
                brand=brands.get(item.brand),
                category=category,
                variant=item.variant,
                unit_size=item.size,
                description=f"{item.full_name}, {item.size}. {shelf.advice}",
                price=sample_price(item.price, number),
                mrp=item.price,
                quantity=sample_stock(number),
                location=f"Aisle {aisle.number}, {shelf.name}",
                action="Opening stock",
                is_featured=number % 23 == 0,
                art=item.art,
                art_color=item.colour,
                art_accent=item.accent,
            )

    def _shop_setup(self, shop):
        for place, address, city in BRANCHES:
            Branch.objects.get_or_create(
                name=f"{shop.name} {place}",
                defaults={"address": address, "city": city, "hours": "Every day, 7 am to 9 pm"},
            )
        for name, fee, free_over in AREAS:
            DeliveryArea.objects.get_or_create(
                name=name, defaults={"fee": fee, "free_over": free_over}
            )
        for code, description, kind, value, min_spend, cap in COUPONS:
            Coupon.objects.get_or_create(
                code=code,
                defaults={
                    "description": description,
                    "kind": kind,
                    "value": value,
                    "min_spend": min_spend,
                    "max_discount": cap,
                },
            )
