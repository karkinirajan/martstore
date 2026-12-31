import pytest
from django.conf import settings
from django.contrib.auth.models import User
from django.test import Client, SimpleTestCase

from orders.models import Branch, DeliveryArea
from products.models import Brand, Category, Department, Product
from stores.models import Membership, Role, Store
from stores.scoping import use_store


class StoreClient(Client):
    """A visitor on the test store's address."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, headers={"host": "testmart.martsummit.test"}, **kwargs)


SimpleTestCase.client_class = StoreClient


@pytest.fixture
def client():
    return StoreClient()


@pytest.fixture(autouse=True)
def store(db):
    """The store that the test client visits."""
    # A unittest class runs this fixture once per test but undoes it once per class.
    shop, _ = Store.objects.get_or_create(
        slug="testmart",
        defaults={"name": "Test Mart", "city": "Kathmandu", "is_complimentary": True},
    )
    with use_store(shop):
        yield shop


@pytest.fixture
def aisle(db):
    return Department.objects.create(name="Rice & Dal", name_ne="चामल", slug="rice-dal", aisle=2)


@pytest.fixture
def shelf(aisle):
    return Category.objects.create(
        department=aisle, name="Rice", name_ne="चामल", slug="rice", keywords="chamal bhat"
    )


@pytest.fixture
def make_product(shelf):
    def make(name="Jira Rice", *, brand=None, **fields):
        if brand:
            brand, _ = Brand.objects.get_or_create(name=brand, slug=brand.lower())
        defaults = {
            "p_sku": f"SKU-{name}",
            "category": shelf,
            "price": 600,
            "mrp": 600,
            "quantity": 50,
            "unit_size": "5 kg",
            "description": name,
            "location": "Aisle 2",
            "action": "Restock",
        }
        return Product.objects.create(name=name, brand=brand, **(defaults | fields))

    return make


@pytest.fixture
def rice(make_product):
    return make_product()


@pytest.fixture
def shopper(db):
    return User.objects.create_user("asha", "asha@example.com", "pw-12345-xyz")


@pytest.fixture
def platform():
    """A visitor on the platform's own site."""
    return Client(headers={"host": settings.MARTSUMMIT_DOMAIN})


@pytest.fixture
def hire(store):
    """Create a user with a role in the store."""

    def make(role, name=None, shop=store):
        name = name or role.value
        user = User.objects.create_user(name, f"{name}@example.com", "pw-12345-xyz")
        Membership.objects.create(store=shop, user=user, role=role)
        return user

    return make


@pytest.fixture
def clerk(hire):
    return hire(Role.STAFF, "clerk")


@pytest.fixture
def manager(hire):
    return hire(Role.MANAGER)


@pytest.fixture
def owner(hire):
    return hire(Role.OWNER)


@pytest.fixture
def kathmandu(db):
    return DeliveryArea.objects.create(name="Kathmandu", fee=100, free_over=2000)


@pytest.fixture
def branch(db):
    return Branch.objects.create(
        name="Test Mart Branch", address="Road 1", city="Kathmandu", hours="7"
    )
