# 8. Brand guide

## The idea

The mark is a summit whose snow is a shop awning, with a door at its foot: a mart at the top. The layouts follow a shop shelf, with a grey rail and a price ticket hanging on it.

## Name

Write **MartSummit**, one word, capital M and S.

## Logo files

| Use | File |
|---|---|
| Normal, on white or pale grounds | `brand/logo/martsummit.svg` |
| On navy or dark photographs | `brand/logo/martsummit-on-dark.svg` |
| Narrow spaces | `brand/logo/martsummit-stacked.svg`, `martsummit-stacked-on-dark.svg` |
| One ink, stamps, engraving | `brand/logo/martsummit-one-colour.svg` |
| App icon, profile pictures | `brand/icons/` |
| Share cards, page covers, email header | `brand/social/` |

Keep clear space around the logo as wide as the door in the mark. Below 100 px wide, use the mark alone. Do not stretch, recolour, outline or shadow it.

## Colours

| Name | Hex | Use |
|---|---|---|
| Gurans | `#c8103f` | the main colour: headers, buttons, links |
| Ink | `#1a2456` | headings, navigation, footers |
| Ticket | `#ffd22e` | price tickets and store name tags, with ink text |
| Rail | `#aebbd0` | shelf rails and borders |
| Back wall | `#e9eff7` | quiet backgrounds |
| Paper | `#ffffff` | the page |

White text is readable on gurans and on ink. Never put it on ticket yellow.

A store replaces gurans with its own colour. The settings page accepts only colours on which white text stays readable.

## Type

- **Baloo 2** for headings, prices and signs.
- **Mukta** for everything else.

Both cover Latin and Devanagari, so English and Nepali match. Both are open fonts and served from the site itself.

## Voice

Plain and short, as a shopkeeper would say it. Say what happens next: "Your store opens as soon as the payment is confirmed." Do not promise what the product does not do.

## Drawing the files again

Everything comes from `brand/build.py`. Change it, then run:

```bash
uv run --no-project --with fonttools --with brotli python brand/build.py
```

It needs `rsvg-convert` and also updates the copies the site serves.
