"""Canonical addresses, robots rules and schema.org data for both kinds of site."""

import json

from django.conf import settings
from django.templatetags.static import static
from django.utils.safestring import mark_safe

# Pages worth finding in a search engine. Every other page asks not to be listed.
PUBLIC_PAGES = {
    # A store's site
    *("index", "departments", "department", "category", "search", "offers", "product"),
    *("stores", "about"),
    # The platform's site
    *("home", "features", "pricing", "help", "contact", "terms", "privacy", "start"),
}


def base_url(request):
    if getattr(request, "store", None):
        return request.store.base_url
    return f"{settings.MARTSUMMIT_SCHEME}://{settings.MARTSUMMIT_DOMAIN}{settings.MARTSUMMIT_PORT}"


def _page_name(request):
    return request.resolver_match.url_name if request.resolver_match else None


def _page_number(request):
    text = request.GET.get("page", "")
    return int(text) if text.isascii() and text.isdecimal() and len(text) < 6 else 1


def canonical(request, number=None):
    """This page's one address: filters and sorting are dropped, later pages keep their number."""
    number = number or _page_number(request)
    return f"{base_url(request)}{request.path}" + (f"?page={number}" if number > 1 else "")


def is_private(request):
    """True for carts, accounts and staff pages, and for filtered or searched lists."""
    return _page_name(request) not in PUBLIC_PAGES or bool(set(request.GET) - {"page"})


def as_script(data):
    """JSON that is safe inside a script element: no text in it can close the element."""
    text = json.dumps(data, ensure_ascii=False)
    for character in "<>&":
        text = text.replace(character, f"\\u{ord(character):04x}")
    return mark_safe(text)  # noqa: S308


def structured(kind, **fields):
    """A schema.org object without its empty fields."""
    filled = {key: value for key, value in fields.items() if value not in (None, "", [], {})}
    return {"@context": "https://schema.org", "@type": kind, **filled}


def breadcrumbs(request, trail):
    """``trail`` is a list of (name, path) from the top of the site to this page."""
    base = base_url(request)
    return structured(
        "BreadcrumbList",
        itemListElement=[
            {"@type": "ListItem", "position": n, "name": name, "item": base + path}
            for n, (name, path) in enumerate(trail, start=1)
        ],
    )


def store_data(store, branches):
    """The shop itself, with each branch as a department customers can visit."""
    place = {"addressCountry": store.country}
    return structured(
        "GroceryStore",
        **{"@id": f"{store.base_url}/#store"},
        name=store.name,
        url=store.base_url + "/",
        description=store.meta_description or store.tagline,
        logo=store.base_url + store.logo.url if store.logo else None,
        image=store.base_url + store.logo.url if store.logo else None,
        email=store.email,
        telephone=store.phone,
        currenciesAccepted=store.currency,
        address={
            "@type": "PostalAddress",
            **({"streetAddress": store.address} if store.address else {}),
            "addressLocality": store.city,
            **place,
        },
        sameAs=[link for link in (store.facebook, store.instagram, store.tiktok) if link],
        department=[
            {
                "@type": "GroceryStore",
                "name": branch.name,
                **({"telephone": branch.phone} if branch.phone else {}),
                "address": {
                    "@type": "PostalAddress",
                    "streetAddress": branch.address,
                    "addressLocality": branch.city,
                    **place,
                },
            }
            for branch in branches
        ],
    )


def share_image(request, path=None):
    """The picture shown when a page is shared: its own, else the site's card."""
    card = "brand/share-card-store.png" if request.store else "brand/share-card.png"
    return base_url(request) + (path or static(card))


def clip(text, length=158):
    """Shorten at a word, for search descriptions."""
    text = " ".join(text.split())
    if len(text) <= length:
        return text
    return text[: length - 1].rsplit(" ", 1)[0].rstrip(",.;:") + "…"
