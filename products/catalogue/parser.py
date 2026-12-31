"""Read the aisle files in ``shelves/`` into plain dataclasses.

File format (one file per department, in aisle order):

    @ Department | Nepali name | art colour accent | #sign colour | aisle number | tagline
    # Category | Nepali name | default art | extra search words
    > One sentence of storage or use advice, shown on every product in the category
    Brand | Name {Variant, Variant} | size=price, size=price | art colour accent

``-`` as the brand means unbranded. A line yields one product per variant and size.
``S/M/L=850`` is shorthand for three sizes at one price. Art, colour and accent are optional.
"""

import re
import zlib
from dataclasses import dataclass, field
from itertools import product as combinations
from pathlib import Path

SHELVES = Path(__file__).parent / "shelves"

COLOURS = {
    "red": "#d42a2a",
    "maroon": "#8c1f3c",
    "pink": "#e8628f",
    "orange": "#ef7d1a",
    "gold": "#d99a12",
    "yellow": "#f5c518",
    "cream": "#f3e3bd",
    "tan": "#c79a63",
    "brown": "#7a4a2a",
    "leaf": "#6aa72e",
    "green": "#23824a",
    "teal": "#118a8f",
    "sky": "#4aa3df",
    "blue": "#1f5fbf",
    "navy": "#1d2f6f",
    "purple": "#7a3e9d",
    "black": "#2f3338",
    "grey": "#8b95a5",
    "white": "#f4f6fa",
}
BRAND_COLOURS = ["red", "orange", "green", "teal", "blue", "navy", "purple", "maroon", "gold"]
ACCENT_COLOURS = ["yellow", "cream", "sky", "leaf", "pink", "orange", "white"]
# A flavour or scent usually decides the second colour on a real pack.
ACCENT_WORDS = {
    "chicken": "orange",
    "masala": "gold",
    "chilli": "red",
    "spicy": "red",
    "tomato": "red",
    "strawberry": "pink",
    "rose": "pink",
    "chocolate": "brown",
    "coffee": "brown",
    "mango": "yellow",
    "lemon": "yellow",
    "orange": "orange",
    "neem": "leaf",
    "aloe": "leaf",
    "mint": "teal",
    "green": "leaf",
    "lavender": "purple",
    "grape": "purple",
    "blueberry": "purple",
    "vanilla": "cream",
    "butter": "yellow",
    "coconut": "white",
    "milk": "white",
    "honey": "gold",
    "apple": "leaf",
    "sea": "sky",
}

# Things that are themselves coloured, so "T-shirt, Navy" is drawn in navy.
TINTED = {
    *("apple", "bucket", "cabbage", "cloth", "eggs", "flask", "flowerpot", "grapes", "kurta"),
    *("mug", "pen", "round", "shoe", "slipper", "sweater", "towel", "trousers", "tshirt"),
}
COLOUR_WORDS = {name: name for name in COLOURS} | {"mustard": "gold", "terracotta": "orange"}
COLOUR_WORDS |= {"clear": "white", "brown": "tan"}


class CatalogueError(ValueError):
    """A line in an aisle file does not follow the format."""


@dataclass(frozen=True)
class Item:
    brand: str
    name: str
    variant: str
    size: str
    price: int
    art: str
    colour: str
    accent: str

    @property
    def full_name(self):
        return f"{self.brand} {self.name}" if self.brand else self.name


@dataclass
class Shelf:
    name: str
    name_ne: str
    art: str
    keywords: str
    advice: str = ""
    items: list[Item] = field(default_factory=list)


@dataclass
class Aisle:
    name: str
    name_ne: str
    art: str
    art_colour: str
    art_accent: str
    sign_colour: str
    number: int
    tagline: str
    shelves: list[Shelf] = field(default_factory=list)


def stable_number(text):
    """A number that is the same on every run and machine (unlike ``hash``)."""
    return zlib.crc32(text.encode())


def _colour(token, where):
    if token not in COLOURS:
        raise CatalogueError(f"{where}: unknown colour {token!r}")
    return COLOURS[token]


def _accent_for(name):
    words = re.findall(r"[a-z]+", name.lower())
    for word in words:
        if word in ACCENT_WORDS:
            return ACCENT_WORDS[word]
    return ACCENT_COLOURS[stable_number(name) % len(ACCENT_COLOURS)]


def _sizes(text, where):
    for part in text.split(","):
        label, equals, price = part.strip().rpartition("=")
        if not equals or not price.strip().isdigit() or int(price) < 1:
            raise CatalogueError(f"{where}: bad size and price {part.strip()!r}")
        for size in label.split("/"):
            yield size.strip(), int(price)


def _items(line, default_art, where):
    parts = [part.strip() for part in line.split("|")]
    if len(parts) not in (3, 4):
        raise CatalogueError(f"{where}: expected brand | name | sizes | art")
    brand = "" if parts[0] == "-" else parts[0]
    look = parts[3].split() if len(parts) == 4 else []
    art = look[0] if look else default_art
    found = re.search(r"\{(.+?)\}", parts[1])
    variants = [v.strip() for v in found.group(1).split(",")] if found else [""]
    for variant, (size, price) in combinations(variants, list(_sizes(parts[2], where))):
        name = parts[1].replace(found.group(0), variant) if found else parts[1]
        colour = look[1] if len(look) > 1 else None
        if colour is None:
            seed = stable_number(brand or name)
            colour = BRAND_COLOURS[seed % len(BRAND_COLOURS)]
        if art in TINTED:
            colour = COLOUR_WORDS.get(variant.lower(), colour)
        accent = look[2] if len(look) > 2 else _accent_for(name)
        if accent == colour:
            accent = "white" if colour != "white" else "sky"
        yield Item(
            brand=brand,
            name=" ".join(name.split()),
            variant=variant,
            size=size,
            price=price,
            art=art,
            colour=_colour(colour, where),
            accent=_colour(accent, where),
        )


def parse(text, source="catalogue"):
    aisle = None
    for number, raw in enumerate(text.splitlines(), start=1):
        line, where = raw.strip(), f"{source}:{number}"
        if not line:
            continue
        marker, body = line[0], [part.strip() for part in line[1:].split("|")]
        try:
            if marker == "@":
                name, name_ne, look, sign_colour, position, tagline = body
                art, colour, accent = look.split()
                aisle = Aisle(
                    name=name,
                    name_ne=name_ne,
                    art=art,
                    art_colour=_colour(colour, where),
                    art_accent=_colour(accent, where),
                    sign_colour=sign_colour,
                    number=int(position),
                    tagline=tagline,
                )
            elif marker == "#":
                name, name_ne, art, keywords = body
                aisle.shelves.append(Shelf(name, name_ne, art, keywords))
            elif marker == ">":
                aisle.shelves[-1].advice = line[1:].strip()
            else:
                shelf = aisle.shelves[-1]
                shelf.items.extend(_items(line, shelf.art, where))
        except (ValueError, AttributeError, IndexError) as error:
            if isinstance(error, CatalogueError):
                raise
            raise CatalogueError(f"{where}: cannot read {line!r}") from error
    if aisle is None:
        raise CatalogueError(f"{source}: no department line")
    return aisle


def load():
    """Every aisle, in file order."""
    return [
        parse(path.read_text(encoding="utf-8"), path.name) for path in sorted(SHELVES.glob("*.txt"))
    ]
