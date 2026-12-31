import pytest
from django.contrib.auth.models import User

from orders.models import Branch, DeliveryArea
from products.models import Brand, Category, Department, Product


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
def clerk(db):
    return User.objects.create_user("clerk", "clerk@example.com", "pw-12345-xyz", is_staff=True)


@pytest.fixture
def kathmandu(db):
    return DeliveryArea.objects.create(name="Kathmandu", fee=100, free_over=2000)


@pytest.fixture
def branch(db):
    return Branch.objects.create(
        name="MartStore Test", address="Road 1", city="Kathmandu", hours="7"
    )
