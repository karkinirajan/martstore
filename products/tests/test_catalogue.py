import re
from pathlib import Path

import pytest
from django.conf import settings
from django.core.management import call_command

from orders.models import Coupon
from products.catalogue import parser
from products.models import Category, Department, Product
from products.templatetags.store import LABELS

SPRITE = Path(settings.BASE_DIR) / "martsummit/static/img/packs.svg"


def test_the_range_is_two_thousand_distinct_products():
    items = [i for aisle in parser.load() for shelf in aisle.shelves for i in shelf.items]
    assert len(items) == 2000
    assert len({(i.full_name.lower(), i.size) for i in items}) == 2000


def test_every_product_has_a_drawing():
    drawings = set(re.findall(r'<symbol id="(\w+)"', SPRITE.read_text()))
    aisles = parser.load()
    used = {i.art for aisle in aisles for shelf in aisle.shelves for i in shelf.items}
    assert used | {aisle.art for aisle in aisles} <= drawings
    assert set(LABELS) <= drawings


def _luminance(colour):
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@pytest.mark.parametrize("aisle", parser.load(), ids=lambda aisle: aisle.name)
def test_white_text_is_readable_on_every_aisle_sign(aisle):
    assert 1.05 / (_luminance(aisle.sign_colour) + 0.05) >= 4.5


def test_a_line_makes_one_product_per_variant_and_size():
    aisle = parser.parse(
        "@ Dairy | दूध | tub blue white | #2c6fb8 | 4 | Milk\n"
        "# Yoghurt | दही | tub | dahi\n"
        "> Keep cold.\n"
        "DDC | Yoghurt, {Plain, Sweet} | 200 ml=55, S/M=70 | tub blue\n"
    )
    items = aisle.shelves[0].items
    assert [(i.full_name, i.size, i.price) for i in items] == [
        ("DDC Yoghurt, Plain", "200 ml", 55),
        ("DDC Yoghurt, Plain", "S", 70),
        ("DDC Yoghurt, Plain", "M", 70),
        ("DDC Yoghurt, Sweet", "200 ml", 55),
        ("DDC Yoghurt, Sweet", "S", 70),
        ("DDC Yoghurt, Sweet", "M", 70),
    ]


@pytest.mark.parametrize(
    "line", ["DDC | Milk", "DDC | Milk | 1 L", "DDC | Milk | 1 L=5 | tub plaid"]
)
def test_a_bad_line_is_reported_with_its_place(line):
    with pytest.raises(parser.CatalogueError, match=r"dairy\.txt:3"):
        parser.parse(
            f"@ D | द | tub blue white | #2c6fb8 | 4 | M\n# Y | द | tub | d\n{line}", "dairy.txt"
        )


def test_seeding_fills_the_store_and_keeps_staff_changes(db):
    call_command("seed_store", store="testmart", verbosity=0)
    assert Product.objects.count() == 2000
    assert Product.objects.on_sale_floor().count() == 2000
    assert Department.objects.count() == 18
    assert not Category.objects.filter(products=None).exists()
    assert not Product.objects.exclude(p_sku__startswith="MS").exists()
    assert Product.objects.values("p_sku").distinct().count() == 2000
    assert all(p.price <= p.mrp for p in Product.objects.all())

    product = Product.objects.order_by("pk").first()
    Product.objects.filter(pk=product.pk).update(price=7, quantity=3)
    Coupon.objects.filter(code="TAJA10").update(is_active=False)
    call_command("seed_store", store="testmart", verbosity=0)
    product.refresh_from_db()
    assert (Product.objects.count(), product.price, product.quantity) == (2000, 7, 3)
    assert not Coupon.objects.get(code="TAJA10").is_active

    call_command("seed_store", store="testmart", refresh=True, verbosity=0)
    product.refresh_from_db()
    assert product.price != 7
