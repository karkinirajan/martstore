from django.utils.functional import SimpleLazyObject

from orders.cart import Cart
from orders.models import PointsEntry
from stores.places import CURRENCIES

from .models import Department, WishlistItem


def shop(request):
    """What a store's header and product cards need. Nothing is queried until used."""
    store = getattr(request, "store", None)
    if store is None or not hasattr(request, "user"):
        return {}
    user = request.user
    return {
        "currency_symbol": CURRENCIES[store.currency].symbol.strip(),
        "aisles": SimpleLazyObject(lambda: list(Department.objects.prefetch_related("categories"))),
        "cart": SimpleLazyObject(lambda: Cart(request.session)),
        "wished_ids": SimpleLazyObject(
            lambda: (
                set(
                    WishlistItem.objects.filter(user=user, product__store=store).values_list(
                        "product_id", flat=True
                    )
                )
                if user.is_authenticated
                else set()
            )
        ),
        "club_points": SimpleLazyObject(lambda: PointsEntry.balance_of(user)),
    }
