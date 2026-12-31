from decimal import Decimal

from django import template
from django.templatetags.static import static
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe

register = template.Library()

# Where the blank label sits on each pack in packs.svg: centre x, centre y, usable width.
LABELS = {
    "biscuit": (78, 153, 80),
    "bottle": (100, 132, 72),
    "box": (94, 105, 80),
    "butter": (84, 156, 92),
    "can": (100, 101, 68),
    "canister": (100, 112, 64),
    "carton": (100, 109, 76),
    "chips": (100, 102, 88),
    "chocolate": (80, 167, 92),
    "clearbag": (100, 145, 80),
    "creamjar": (100, 171, 96),
    "cup": (100, 128, 76),
    "detergent": (100, 141, 84),
    "freezerbag": (100, 110, 88),
    "icecream": (100, 148, 88),
    "incense": (100, 163, 96),
    "jar": (100, 140, 112),
    "meattray": (100, 179, 72),
    "milkpouch": (100, 109, 76),
    "noodlepack": (100, 123, 100),
    "oilbottle": (100, 141, 68),
    "oiljar": (100, 142, 84),
    "petbag": (100, 87, 84),
    "pouch": (100, 106, 80),
    "pump": (100, 135, 76),
    "sack": (100, 117, 84),
    "saucebottle": (100, 142, 76),
    "seedpack": (100, 87, 80),
    "shampoo": (100, 125, 72),
    "soap": (85, 152, 98),
    "softpack": (100, 123, 104),
    "spray": (100, 132, 68),
    "spraybottle": (100, 141, 76),
    "sweetbox": (100, 159, 92),
    "talc": (100, 124, 68),
    "teabox": (93, 121, 86),
    "tin": (100, 145, 92),
    "toothpaste": (88, 162, 92),
    "tub": (100, 147, 84),
    "tube": (100, 93, 56),
}


@register.filter
def rupees(amount):
    """``1234567.5`` becomes ``Rs. 12,34,567.50`` (Nepali grouping; paisa only when present)."""
    amount = Decimal(amount or 0).quantize(Decimal("0.01"))
    sign = "-" if amount < 0 else ""
    whole, paisa = f"{abs(amount):.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    text = ",".join([*groups, tail])
    return f"Rs. {sign}{text}" + (f".{paisa}" if paisa != "00" else "")


def _label_lines(product):
    """The brand and variant for a branded pack, or the product name split over two lines."""
    if product.brand:
        return [
            product.brand.name,
            product.variant or product.name.removeprefix(product.brand.name),
        ]
    words = product.name.split("(")[0].replace(",", "").split()
    if len(words) < 2:
        return words
    middle = (len(words) + 1) // 2
    return [" ".join(words[:middle]), " ".join(words[middle:])]


def _drawing(item, label=""):
    return format_html(
        '<svg class="art" viewBox="0 0 200 200" '
        'preserveAspectRatio="xMidYMax meet" style="--a:{};--b:{}" aria-hidden="true" '
        'focusable="false"><use href="{}#{}"/>{}</svg>',
        item.art_color,
        item.art_accent,
        static("img/packs.svg"),
        item.art,
        label,
    )


@register.simple_tag
def art(item):
    """The plain drawing for a department or category."""
    return _drawing(item)


@register.simple_tag
def pack(product):
    """The product photo if staff uploaded one, else its drawing with a printed label."""
    if product.image:
        return format_html('<img class="art" src="{}" alt="" loading="lazy">', product.image.url)
    if product.art not in LABELS:
        return _drawing(product)
    x, y, width = LABELS[product.art]
    lines = [line for line in _label_lines(product) if line]
    rows = []
    for index, line in enumerate(lines):
        size = min(20 if index == 0 else 13, width / (0.58 * len(line)))
        rows.append((x, y + (7 if len(lines) == 1 else (0, 16)[index]), f"{size:.1f}", line))
    label = format_html_join("", '<text x="{}" y="{}" font-size="{}">{}</text>', rows)
    return _drawing(product, label)


@register.simple_tag
def icon(name):
    return format_html(
        '<svg class="icon" aria-hidden="true" focusable="false"><use href="{}#{}"/></svg>',
        static("img/icons.svg"),
        name,
    )


@register.simple_tag
def stars(rating):
    """Five stars with ``rating`` of them filled, announced as one phrase."""
    filled = round(rating or 0)
    shapes = "".join("★" if n < filled else "☆" for n in range(5))
    return format_html(
        '<span class="stars" role="img" aria-label="{} out of 5">{}</span>',
        f"{rating:.1f}".removesuffix(".0"),
        mark_safe(shapes),  # noqa: S308  (only the two star characters above)
    )


@register.simple_tag(takes_context=True)
def in_cart(context, product):
    return context["cart"].quantities.get(product.pk, 0)


@register.simple_tag(takes_context=True)
def query(context, **changes):
    """The current query string with ``changes`` applied; an empty value removes a key."""
    params = context["request"].GET.copy()
    for key, value in changes.items():
        if value in (None, ""):
            params.pop(key, None)
        else:
            params[key] = value
    return f"?{params.urlencode()}" if params else "?"
