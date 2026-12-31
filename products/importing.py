"""Products in and out as CSV, so a shop can be stocked from a spreadsheet."""

import csv
import io
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils.text import slugify

from stores.limits import room_for_products

from .models import Brand, Category, Product

COLUMNS = ["sku", "name", "category", "brand", "size", "price", "mrp", "stock", "description"]
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
MAX_PROBLEMS = 20


class ImportProblems(Exception):
    """The file was not imported. ``args[0]`` lists what to fix, by row."""


def _for_spreadsheet(text):
    """Excel runs a cell that starts like a formula. A quote in front makes it plain text."""
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def _from_spreadsheet(text):
    text = text.strip()
    return text[1:] if text[:1] == "'" and _for_spreadsheet(text[1:]) != text[1:] else text


def _money(text, name):
    try:
        amount = Decimal(text.replace(",", ""))
    except InvalidOperation:
        raise ValueError(f"{name} {text!r} is not a number") from None
    if not amount.is_finite() or not 0 <= amount < 10**8:
        raise ValueError(f"{name} must be between 0 and 99,999,999")
    return amount.quantize(Decimal("0.01"))


def _read(data):
    if len(data) > MAX_BYTES:
        raise ImportProblems(["The file is over 2 MB. Split it into smaller files."])
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ImportProblems(["Save the file as “CSV UTF-8” and try again."]) from None
    reader = csv.DictReader(io.StringIO(text))
    heads = [(head or "").strip().lower() for head in reader.fieldnames or []]
    missing = {"sku", "name", "category", "price", "stock"} - set(heads)
    if missing:
        raise ImportProblems([f"Missing columns: {', '.join(sorted(missing))}."])
    reader.fieldnames = heads
    try:
        rows = [
            row for row in reader if any(isinstance(v, str) and v.strip() for v in row.values())
        ]
    except csv.Error as error:
        raise ImportProblems([f"The file cannot be read as CSV: {error}."]) from error
    if not rows:
        raise ImportProblems(["The file has no products."])
    if len(rows) > MAX_ROWS:
        raise ImportProblems([f"The file has more than {MAX_ROWS:,} products. Split it."])
    return rows


def _fields(row, categories):
    cell = {name: _from_spreadsheet(row.get(name) or "") for name in COLUMNS}
    for name, limit in (("sku", 100), ("name", 200), ("size", 40), ("brand", 80)):
        if len(cell[name]) > limit:
            raise ValueError(f"{name} is longer than {limit} letters")
    if not cell["sku"] or not cell["name"]:
        raise ValueError("sku and name are both needed")
    category = categories.get(cell["category"].lower())
    if category is None:
        raise ValueError(f"there is no category called {cell['category']!r}")
    if not cell["stock"].isascii() or not cell["stock"].isdecimal() or len(cell["stock"]) > 7:
        raise ValueError("stock must be a whole number")
    price = _money(cell["price"], "price")
    mrp = _money(cell["mrp"], "mrp") if cell["mrp"] else price
    if price <= 0:
        raise ValueError("price must be above 0")
    if mrp < price:
        raise ValueError("mrp cannot be lower than price")
    return cell, {
        "name": cell["name"],
        "category": category,
        "unit_size": cell["size"],
        "price": price,
        "mrp": mrp,
        "quantity": int(cell["stock"]),
        "description": cell["description"] or f"{cell['name']}, {cell['size']}".rstrip(", "),
    }


def _brand(name, brands):
    if not name:
        return None
    key = name.lower()
    if key not in brands:
        slug = slugify(name)[:90] or "brand"
        same = next((b for b in brands.values() if b.slug == slug), None)
        brands[key] = same or Brand.objects.create(name=name, slug=slug)
    return brands[key]


@transaction.atomic
def import_products(store, data):
    """Add new products and update those whose SKU exists. All rows go in, or none do."""
    rows = _read(data)
    categories = {c.name.lower(): c for c in Category.objects.all()}
    brands = {b.name.lower(): b for b in Brand.objects.all()}
    known, repeated = {}, set()
    for product in Product.objects.all():
        if product.p_sku in known:
            repeated.add(product.p_sku)
        known[product.p_sku] = product
    problems, seen, ready = [], set(), []
    for number, row in enumerate(rows, start=2):  # row 1 is the headings
        try:
            cell, fields = _fields(row, categories)
            if cell["sku"] in seen:
                raise ValueError(f"sku {cell['sku']!r} is in the file twice")
            if cell["sku"] in repeated:
                raise ValueError(f"two of your products already share sku {cell['sku']!r}")
        except ValueError as problem:
            problems.append(f"Row {number}: {problem}.")
            continue
        seen.add(cell["sku"])
        ready.append((cell, fields))
    added = sum(cell["sku"] not in known for cell, _ in ready)
    room = room_for_products(store)
    if room is not None and added > room:
        problems.append(f"Your plan has room for {room:,} more products and this adds {added:,}.")
    if problems:
        more = len(problems) - MAX_PROBLEMS
        raise ImportProblems(problems[:MAX_PROBLEMS] + ([f"And {more} more."] if more > 0 else []))

    for cell, fields in ready:
        product = known.get(cell["sku"]) or Product(p_sku=cell["sku"])
        if product.pk is None:
            category = fields["category"]
            product.location = category.name
            product.art = category.art
            product.art_color, product.art_accent = category.art_color, category.art_accent
        for name, value in fields.items():
            setattr(product, name, value)
        product.brand = _brand(cell["brand"], brands)
        product.action = "Imported from a file"
        product.save()
    return added, len(ready) - added


def export_products():
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(COLUMNS)
    for p in Product.objects.select_related("brand", "category").order_by("pk").iterator():
        words = [p.p_sku, p.name, p.category.name if p.category else ""]
        words += [p.brand.name if p.brand else "", p.unit_size, p.description]
        *front, description = map(_for_spreadsheet, words)
        writer.writerow([*front, p.price, p.mrp, p.quantity, description])
    return "\ufeff" + out.getvalue()  # the mark makes Excel read Nepali text correctly
