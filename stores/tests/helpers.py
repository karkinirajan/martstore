from django.test import Client

from products.models import Category, Department, Product
from stores.middleware import SessionPlaceMiddleware
from stores.models import Store
from stores.scoping import use_store


class Visitor(Client):
    """A browser on one host. Logging it in ties the session to that host, as the site does."""

    def __init__(self, host="testmart.martsummit.test", **kwargs):
        super().__init__(headers={"host": host}, **kwargs)
        self.host = host

    def _login(self, user, backend=None):
        super()._login(user, backend)
        session = self.session
        session[SessionPlaceMiddleware.KEY] = self.host
        session.save()


def other_store(slug="othermart", **fields):
    defaults = {"name": "Other Mart", "city": "Pokhara", "is_complimentary": True}
    return Store.objects.create(slug=slug, **(defaults | fields))


def visitor(store, user=None):
    """A client on the store's own address."""
    client = Visitor(store.host)
    if user:
        client.force_login(user)
    return client


def log_in_from_shop(shop, store, username, after="/orders/"):
    """Log in as a shopper on the store's own domain does. Returns the path of the link back."""
    there = shop.get("/users/login/", {"next": after})["Location"]
    path = there.removeprefix(f"http://{store.platform_host}")
    office = Visitor(store.platform_host)
    assert office.get(path).status_code == 200
    reply = office.post(path, {"username": username, "password": "pw-12345-xyz"})
    assert reply["Location"].startswith(f"http://{store.host}/enter/?token=")
    return reply["Location"].removeprefix(f"http://{store.host}")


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
