"""Turn a single-shop database into the platform's first store.

The old shop keeps all of its rows and stays open without a plan. Its staff keep their access:
superusers become owners and staff become staff. Nothing happens on an empty database.
"""

from django.db import migrations

OWNED = [
    *(("products", name) for name in ("Department", "Category", "Brand", "Product")),
    *(("orders", name) for name in ("Branch", "DeliveryArea", "Coupon", "Order", "PointsEntry")),
]


def adopt(apps, schema_editor):
    owned = [apps.get_model(*label) for label in OWNED]
    if not any(model.objects.filter(store=None).exists() for model in owned):
        return
    branch = apps.get_model("orders", "Branch").objects.order_by("pk").first()
    store = apps.get_model("stores", "Store").objects.create(
        name="MartSummit Store",
        slug="martsummit-store",
        city=branch.city if branch else "Kathmandu",
        is_complimentary=True,
    )
    for model in owned:
        model.objects.filter(store=None).update(store=store)
    Membership = apps.get_model("stores", "Membership")
    for user in apps.get_model("auth", "User").objects.filter(is_staff=True, is_active=True):
        Membership.objects.create(
            store=store, user=user, role="owner" if user.is_superuser else "staff"
        )


class Migration(migrations.Migration):
    dependencies = [
        ("stores", "0001_initial"),
        ("products", "0006_add_store"),
        ("orders", "0002_add_store"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [migrations.RunPython(adopt, migrations.RunPython.noop)]
