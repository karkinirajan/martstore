from django.test import Client

from products.models import Category, Department, Product
from stores.models import Store
from stores.scoping import use_store


def other_store(slug="othermart", **fields):
    defaults = {"name": "Other Mart", "city": "Pokhara", "is_complimentary": True}
    return Store.objects.create(slug=slug, **(defaults | fields))


def visitor(store, user=None):
    """A client on the store's own address."""
    client = Client(headers={"host": store.host})
    if user:
        client.force_login(user)
    return client


def stock(store, name="Other Rice", **fields):
    """One product on sale in ``store``."""
    with use_store(store):
        aisle, _ = Department.objects.get_or_create(
            slug="rice-dal", defaults={"name": "Rice & Dal", "aisle": 2}
        )
        shelf, _ = Category.objects.get_or_create(
            slug="rice", defaults={"department": aisle, "name": "Rice"}
        )
        defaults = {
            **{"p_sku": f"SKU-{name}", "category": shelf, "price": 500, "mrp": 500},
            **{"quantity": 9, "description": name, "location": "L", "action": "N"},
        }
        return Product.objects.create(name=name, **(defaults | fields))
