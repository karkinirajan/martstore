from stores.mail import send


def order_placed(order):
    store = order.store
    context = {
        "store": store,
        "order": order,
        "items": list(order.items.all()),
        "track_url": store.url("track"),
        "staff_url": store.url("staff_orders"),
    }
    if order.email:
        send(
            f"{store.name}: order {order.number} received",
            "order_customer",
            context,
            to=order.email,
            reply_to=store.email,
        )
    if store.email:
        send(f"New order {order.number}", "order_store", context, to=store.email)
