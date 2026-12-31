"""Keeps every store's rows apart.

A model that belongs to a store inherits ``StoreOwned``. Its ``objects`` manager only ever sees
the current store, which the middleware sets from the host name. With no current store it sees
nothing, so a forgotten filter shows an empty page and never another store's data.

``all_stores`` is the one way around that. Use it only in platform code (admin, commands).
"""

from contextlib import contextmanager
from contextvars import ContextVar

from django.db import models

_current = ContextVar("current_store", default=None)


class NoStoreSelected(RuntimeError):
    """A store's row was about to be saved without saying which store it belongs to."""


def current_store():
    return _current.get()


@contextmanager
def use_store(store):
    token = _current.set(store)
    try:
        yield store
    finally:
        _current.reset(token)


def claim(row):
    """Give an unsaved row to the current store."""
    if row.store_id is None:
        store = current_store()
        if store is None:
            raise NoStoreSelected(f"{type(row).__name__} needs a store.")
        row.store = store


class StoreQuerySet(models.QuerySet):
    def bulk_create(self, objs, *args, **kwargs):
        objs = list(objs)
        for row in objs:
            claim(row)
        return super().bulk_create(objs, *args, **kwargs)


class StoreManager(models.Manager.from_queryset(StoreQuerySet)):
    def get_queryset(self):
        rows, store = super().get_queryset(), current_store()
        return rows.none() if store is None else rows.filter(store=store)


class StoreOwned(models.Model):
    # No reverse accessor: ``store.products`` would go through the scoped manager and mislead.
    store = models.ForeignKey(
        "stores.Store", on_delete=models.CASCADE, related_name="+", editable=False
    )

    objects = StoreManager()
    all_stores = models.Manager()  # noqa: DJ012  (Ruff reads the second manager as a field)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        claim(self)
        super().save(*args, **kwargs)
