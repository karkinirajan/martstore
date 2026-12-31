"""Draw every MartSummit brand file from one set of shapes and colours.

    uv run --no-project --with fonttools --with brotli python brand/build.py

Needs ``rsvg-convert`` (librsvg) for the PNG files. Letters are saved as outlines, so the logo
looks the same on a machine without the font.
"""

import re
import struct
import subprocess
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).parent
STATIC = HERE.parent / "martsummit/static"
SITE = STATIC / "brand"

GURANS, INK, TICKET, PAPER = "#c8103f", "#1a2456", "#ffd22e", "#ffffff"
BACK, RAIL, RAIL_LIGHT = "#e9eff7", "#aebbd0", "#d5deeb"

FONTS = {
    weight: TTFont(STATIC / f"vendor/fonts/baloo-2-latin-{weight}-normal.woff2")
    for weight in (600, 800)
}


def text(words, x, y, size, fill, weight=800, anchor="start"):
    """``words`` as outlines, with their baseline at ``y``. Returns (svg, width)."""
    font = FONTS[weight]
    glyphs, names, scale = font.getGlyphSet(), font.getBestCmap(), size / font["head"].unitsPerEm
    width = sum(glyphs[names[ord(c)]].width for c in words) * scale
    at = x - {"start": 0, "middle": width / 2, "end": width}[anchor]
    pen = SVGPathPen(glyphs, ntos=lambda n: f"{n:.2f}".rstrip("0").rstrip("."))
    for c in words:
        glyph = glyphs[names[ord(c)]]
        glyph.draw(TransformPen(pen, (scale, 0, 0, -scale, at, y)))
        at += glyph.width * scale
    return f'<path fill="{fill}" d="{pen.getCommands()}"/>', width


def peak(hill, awning, door):
    """The mark on a 64 grid: a summit whose snow is a shop awning, with a door at its foot."""
    return (
        f'<path fill="{hill}" d="M29.2 11.6Q32 7.2 34.8 11.6L56.6 48.5Q59.4 54 53.4 54H10.6'
        f'Q4.6 54 7.4 48.5Z"/>'
        f'<path fill="{awning}" d="M29.2 11.6Q32 7.2 34.8 11.6L45.2 29.2A4.4 4.4 0 0 1 36.4 29.2'
        f'A4.4 4.4 0 0 1 27.6 29.2A4.4 4.4 0 0 1 18.8 29.2Z"/>'
        f'<path fill="{door}" d="M26.5 54V45.5A5.5 5.5 0 0 1 37.5 45.5V54Z"/>'
    )


def tile(radius=14, scale=1.0, ground=GURANS):
    move = f' transform="translate({32 - 32 * scale} {32 - 32 * scale}) scale({scale})"'
    return (
        f'<rect width="64" height="64" rx="{radius}" fill="{ground}"/>'
        f"<g{move}>{peak(PAPER, TICKET, ground)}</g>"
    )


def svg(width, height, body, label="MartSummit"):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}" '
        f'role="img" aria-label="{label}">{body}</svg>\n'
    )


def lockup(ink, summit, mark):
    """The mark and the name side by side."""
    first, w1 = text("Mart", 78, 47, 50, ink)
    second, w2 = text("Summit", 78 + w1, 47, 50, summit)
    return svg(78 + w1 + w2 + 2, 64, mark + first + second)


def stacked(ink, summit, mark):
    _, w1 = text("Mart", 0, 0, 40, ink)
    _, w2 = text("Summit", 0, 0, 40, summit)
    wide, left = max(w1 + w2, 88) + 16, 8
    first, _ = text("Mart", left, 134, 40, ink)
    second, _ = text("Summit", left + w1, 134, 40, summit)
    at = f'<g transform="translate({wide / 2 - 44} 4) scale(1.375)">{mark}</g>'
    return svg(wide, 148, at + first + second)


# Drawings of goods, taken from the shop's own sprite

SPRITE = dict(
    re.findall(r'<symbol id="(\w+)"[^>]*>(.*?)</symbol>', (STATIC / "img/packs.svg").read_text())
)


def good(name, colour, accent, x, foot, size):
    """One product standing on the line ``foot``."""
    body = SPRITE[name].replace("var(--a)", colour).replace("var(--b)", accent)
    return f'<g transform="translate({x} {foot - size}) scale({size / 200})">{body}</g>'


GOODS = [
    ("sack", "#d99a12", "#f3e3bd"),
    ("milkpouch", "#1f5fbf", "#f4f6fa"),
    ("noodlepack", "#d42a2a", "#f5c518"),
    ("teabox", "#23824a", "#f5c518"),
    ("cauliflower", "#6aa72e", "#f4f6fa"),
    ("oilbottle", "#ef7d1a", "#f5c518"),
    ("biscuit", "#7a3e9d", "#f3e3bd"),
    ("jar", "#118a8f", "#f3e3bd"),
    ("soap", "#e8628f", "#f4f6fa"),
    ("carrot", "#ef7d1a", "#6aa72e"),
    ("can", "#d42a2a", "#f4f6fa"),
    ("chips", "#f5c518", "#d42a2a"),
    ("eggs", "#c79a63", "#f4f6fa"),
    ("diyo", "#d99a12", "#ef7d1a"),
]


def terraces(centre, top, steps, size, gap, step, skip=0):
    """A hillside of shop shelves: each terrace is a rail with goods on it."""
    out, n = [], skip
    for level in range(steps):
        count, foot = 1 + level * 2, top + size + level * step
        wide = count * (size + gap) + gap * 2
        left = centre - wide / 2
        out.append(
            f'<rect x="{left}" y="{foot}" width="{wide}" height="{size * 0.09}" '
            f'fill="{RAIL_LIGHT}"/>'
            f'<rect x="{left}" y="{foot + size * 0.09}" width="{wide}" height="{size * 0.13}" '
            f'fill="{RAIL}"/>'
        )
        for index in range(count):
            name, colour, accent = GOODS[n % len(GOODS)]
            x = left + gap * 1.5 + index * (size + gap)
            out.append(good(name, colour, accent, x, foot, size))
            n += 1
    return "".join(out)


def share_card(name=True):
    """1200 by 630, for links shared on social sites. Without the name it suits any store."""
    ground = f'<rect width="1200" height="630" fill="{BACK}"/>'
    if not name:
        band = f'<rect y="560" width="1200" height="70" fill="{GURANS}"/>'
        return svg(1200, 630, ground + terraces(600, 32, 3, 142, 14, 172) + band, "Groceries")
    words = "".join(
        [
            f'<g transform="translate(70 84) scale(1.15)">{tile()}</g>',
            text("Mart", 164, 138, 60, INK)[0],
            text("Summit", 164 + text("Mart", 0, 0, 60, INK)[1], 138, 60, GURANS)[0],
            text("Put your mart", 70, 296, 70, INK)[0],
            text("online, under", 70, 368, 70, INK)[0],
            text("your own name.", 70, 440, 70, INK)[0],
            text("Online stores for marts in Nepal and beyond", 70, 508, 26, "#27304d", 600)[0],
        ]
    )
    band = f'<rect y="596" width="1200" height="34" fill="{GURANS}"/>'
    return svg(1200, 630, ground + terraces(925, 96, 3, 96, 4, 142) + band + words)


def banner(width, height, goods=True):
    """A wide cover for a profile page, with the logo clear of the avatar's corner."""
    k = height / 500
    name_width = text("MartSummit", 0, 0, 120 * k, INK)[1]
    left = (width - name_width - 150 * k) / 2 if not goods else width * 0.09
    body = (
        f'<rect width="{width}" height="{height}" fill="{GURANS}"/>'
        f'<g transform="translate({left} {150 * k}) scale({2 * k})">'
        f"{peak(PAPER, TICKET, GURANS)}</g>"
        + text("MartSummit", left + 146 * k, 252 * k, 120 * k, PAPER)[0]
        + text("Online stores for marts", left + 150 * k, 320 * k, 44 * k, PAPER, 600)[0]
    )
    if goods:
        body += terraces(width * 0.77, 26 * k, 3, 108 * k, 8 * k, 150 * k)
    return svg(width, height, body)


def png(source, target, width, height=None):
    size = ["-w", str(width)] + (["-h", str(height)] if height else [])
    subprocess.run(["rsvg-convert", *size, "-o", target, source], check=True)


def ico(pictures, target):
    """Pack PNG files into one .ico."""
    data = [Path(p).read_bytes() for p in pictures]
    at = 6 + 16 * len(data)
    head, body = struct.pack("<HHH", 0, 1, len(data)), b""
    for blob in data:
        side = struct.unpack(">I", blob[16:20])[0]
        head += struct.pack("<BBBBHHII", side % 256, side % 256, 0, 0, 1, 32, len(blob), at)
        at, body = at + len(blob), body + blob
    Path(target).write_bytes(head + body)


def main():
    drawings = {
        "logo/martsummit.svg": lockup(INK, GURANS, tile()),
        "logo/martsummit-on-dark.svg": lockup(PAPER, PAPER, tile()),
        "logo/martsummit-one-colour.svg": lockup(INK, INK, tile(ground=INK).replace(TICKET, PAPER)),
        "logo/martsummit-stacked.svg": stacked(INK, GURANS, tile()),
        "logo/martsummit-stacked-on-dark.svg": stacked(PAPER, PAPER, tile()),
        "icons/mark.svg": svg(64, 64, tile()),
        "icons/mark-square.svg": svg(64, 64, tile(radius=0, scale=0.92)),
        "icons/mark-maskable.svg": svg(64, 64, tile(radius=0, scale=0.72)),
        "social/summit.svg": svg(760, 560, terraces(380, 0, 3, 150, 0, 184), "Goods on shelves"),
        "social/share-card.svg": share_card(),
        "social/share-card-store.svg": share_card(name=False),
        "social/cover-facebook.svg": banner(1640, 624),
        "social/cover-linkedin.svg": banner(1584, 396),
        "social/cover-x.svg": banner(1500, 500),
        "social/email-header.svg": banner(1200, 240, goods=False),
    }
    for name, drawing in drawings.items():
        (HERE / name).write_text(drawing)

    for name in ("martsummit", "martsummit-on-dark", "martsummit-stacked"):
        png(HERE / f"logo/{name}.svg", HERE / f"logo/{name}.png", 1200)
    for name, wide, high in (
        ("share-card", 1200, 630),
        ("share-card-store", 1200, 630),
        ("cover-facebook", 1640, 624),
        ("cover-linkedin", 1584, 396),
        ("cover-x", 1500, 500),
        ("email-header", 1200, 240),
    ):
        png(HERE / f"social/{name}.svg", HERE / f"social/{name}.png", wide, high)
    for name, source, side in (
        ("favicon-16", "mark", 16),
        ("favicon-32", "mark", 32),
        ("favicon-48", "mark", 48),
        ("apple-touch-icon", "mark-square", 180),
        ("icon-192", "mark", 192),
        ("icon-512", "mark", 512),
        ("icon-maskable-512", "mark-maskable", 512),
        ("avatar-1024", "mark-square", 1024),
    ):
        png(HERE / f"icons/{source}.svg", HERE / f"icons/{name}.png", side)
    ico([HERE / f"icons/favicon-{n}.png" for n in (16, 32, 48)], HERE / "icons/favicon.ico")

    # The files the site itself serves
    SITE.mkdir(exist_ok=True)
    for name in (
        *("logo/martsummit.svg", "logo/martsummit-on-dark.svg", "logo/martsummit.png"),
        *("icons/mark.svg", "icons/favicon.ico", "icons/apple-touch-icon.png"),
        *("icons/icon-192.png", "icons/icon-512.png", "icons/icon-maskable-512.png"),
        *("social/share-card.png", "social/share-card-store.png"),
        "social/summit.svg",
    ):
        (SITE / Path(name).name).write_bytes((HERE / name).read_bytes())


if __name__ == "__main__":
    main()
