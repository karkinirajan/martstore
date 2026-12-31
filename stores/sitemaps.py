from django.contrib.sitemaps import Sitemap
from django.db.models import Max
from django.urls import reverse

from products.models import Category, Department, Product


class PageMap(Sitemap):
    def __init__(self, *names):
        self.names = names

    def items(self):
        return self.names

    def location(self, name):
        return reverse(name)


class StorePages(PageMap):
    """Lists with nothing in them ask not to be indexed, so they are not in the sitemap either."""

    def items(self):
        on_sale = Product.objects.on_sale_floor()
        empty = {"search": not on_sale.exists(), "offers": not on_sale.discounted().exists()}
        return [name for name in self.names if not empty.get(name)]


class DepartmentMap(Sitemap):
    def items(self):
        on_sale = Product.objects.on_sale_floor()
        return Department.objects.filter(categories__products__in=on_sale).order_by("pk").distinct()


class CategoryMap(Sitemap):
    def items(self):
        on_sale = Product.objects.on_sale_floor()
        return (
            Category.objects.filter(products__in=on_sale)
            .select_related("department")
            .annotate(changed=Max("products__updated_at"))
            .order_by("pk")
        )

    def lastmod(self, category):
        return category.changed


class ProductMap(Sitemap):
    limit = 5000

    def items(self):
        return Product.objects.on_sale_floor().order_by("pk").only("pk", "slug", "updated_at")

    def lastmod(self, product):
        return product.updated_at


STORE_MAPS = {
    "pages": StorePages("index", "departments", "offers", "search", "stores", "about"),
    "departments": DepartmentMap,
    "categories": CategoryMap,
    "products": ProductMap,
}
PLATFORM_MAPS = {
    "pages": PageMap(
        *("home", "features", "pricing", "start", "help", "contact", "terms", "privacy")
    )
}
