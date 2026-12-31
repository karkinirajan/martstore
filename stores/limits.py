"""What a store's plan still leaves room for. None means there is no limit."""


def room_for_products(store):
    from products.models import Product

    if store.product_limit is None:
        return None
    return max(0, store.product_limit - Product.all_stores.filter(store=store).count())


def team_size(store):
    """The people in the team and those invited to it."""
    waiting = sum(not invitation.has_expired for invitation in store.invitations.all())
    return store.members.count() + waiting


def room_in_team(store):
    if store.team_limit is None:
        return None
    return max(0, store.team_limit - team_size(store))
