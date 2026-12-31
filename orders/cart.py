"""The shopping cart: product ids and quantities kept in the visitor's session."""

from dataclasses import dataclass
from decimal import Decimal

from products.models import Product

SESSION_KEY = "cart"
COUPON_KEY = "coupon"
MAX_PER_LINE = 24


@dataclass
class Line:
    product: Product
    quantity: int

    @property
    def total(self):
        return self.product.price * self.quantity

    @property
    def saving(self):
        return self.product.saving * self.quantity

    @property
    def limit(self):
        return min(self.product.quantity, MAX_PER_LINE)

    @property
    def is_short(self):
        """Stock fell below what is in the cart since it was added."""
        return self.quantity > self.product.quantity


class Cart:
    def __init__(self, session):
        self.session = session
        self.quantities = {int(k): v for k, v in session.get(SESSION_KEY, {}).items()}
        self._lines = None

    def _save(self):
        self.session[SESSION_KEY] = {str(k): v for k, v in self.quantities.items()}
        self._lines = None

    def set(self, product, quantity):
        """Set a line's quantity, capped by stock, and return what was actually set."""
        quantity = max(0, min(quantity, product.quantity, MAX_PER_LINE))
        if quantity:
            self.quantities[product.pk] = quantity
        else:
            self.quantities.pop(product.pk, None)
        self._save()
        return quantity

    def add(self, product, quantity=1):
        return self.set(product, self.quantities.get(product.pk, 0) + quantity)

    def clear(self):
        self.quantities = {}
        self._save()
        self.session.pop(COUPON_KEY, None)

    @property
    def lines(self):
        """Lines still on sale, in the order they were added."""
        if self._lines is None:
            on_sale = Product.objects.on_sale_floor().for_cards().in_bulk(self.quantities)
            self._lines = [
                Line(on_sale[pk], qty) for pk, qty in self.quantities.items() if pk in on_sale
            ]
        return self._lines

    @property
    def count(self):
        return sum(line.quantity for line in self.lines)

    @property
    def goods_total(self):
        return sum((line.total for line in self.lines), Decimal(0))

    @property
    def saving(self):
        return sum((line.saving for line in self.lines), Decimal(0))

    @property
    def has_shortage(self):
        return any(line.is_short for line in self.lines)

    @property
    def coupon_code(self):
        return self.session.get(COUPON_KEY, "")

    @coupon_code.setter
    def coupon_code(self, code):
        self.session[COUPON_KEY] = code
