"""Give products from the inventory-only version a name and an address in the shop.

They have no price or category yet, so the shop does not show them until staff add both.
"""

from django.db import migrations
from django.utils.text import slugify


def fill(apps, schema_editor):
    Product = apps.get_model("products", "Product")
    used = set()
    for product in Product.objects.order_by("pk").iterator():
        base = slugify(product.p_sku)[:200] or "product"
        slug, n = base, 2
        while slug in used:
            slug, n = f"{base}-{n}", n + 1
        used.add(slug)
        product.name = product.p_sku[:200]
        product.slug = slug
        product.save(update_fields=["name", "slug"])


class Migration(migrations.Migration):
    dependencies = [("products", "0003_store_range")]
    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
