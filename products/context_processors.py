from django.utils.functional import SimpleLazyObject

from orders.cart import Cart
from orders.models import PointsEntry

from .models import Department, WishlistItem


def store(request):
    """What the header and product cards need on every page. Nothing is queried until used."""
    user = request.user
    return {
        "aisles": SimpleLazyObject(lambda: list(Department.objects.prefetch_related("categories"))),
        "cart": SimpleLazyObject(lambda: Cart(request.session)),
        "wished_ids": SimpleLazyObject(
            lambda: (
                set(WishlistItem.objects.filter(user=user).values_list("product_id", flat=True))
                if user.is_authenticated
                else set()
            )
        ),
        "club_points": SimpleLazyObject(lambda: PointsEntry.balance_of(user)),
    }
