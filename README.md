# MartStore

An online supermarket for Nepal: 18 aisles, 2,000 products, a cart and checkout, order tracking, and the staff screens to run it.

## Contents

1. [Features](#features)
2. [Stack](#stack)
3. [Quickstart](#quickstart)
4. [The product range](#the-product-range)
5. [Configuration](#configuration)
6. [Testing](#testing)
7. [Project structure](#project-structure)
8. [Deployment](#deployment)
9. [License](#license)

## Features

**Shopping**

- Departments and categories in English and Nepali, and a search that knows local words (`chamal`, `chiya`, `sabun`) and suggests products as you type.
- Filters for brand, price, offers and stock, kept in the URL; prices per kg, sizes and related products.
- Cart, coupons, home delivery by area or store pickup, and time slots up to seven days ahead.
- Guest checkout, order tracking by order number and phone, cancellation before packing, buy again, printable bill.
- MartStore Club: 1 point for each Rs. 100 of goods on completed orders, worth Rs. 1 each.
- Saved list, and reviews from customers whose order was completed.

**Running the store**

- Orders (`/staff/orders/`): move each order one step at a time, or cancel it and return its stock.
- Inventory (`/inventory/`): search, low and out-of-stock views. Staff can look; only superusers can add, edit or delete.
- Django admin (`/admin/`): stores, delivery areas, coupons, departments and brands.

Payment is on delivery or pickup (cash, wallet QR or card machine). There is no online payment gateway.

## Stack

Python 3.13, Django 5.2 LTS, Bootstrap 5 via django-crispy-forms, Pillow, WhiteNoise, gunicorn; SQLite by default or PostgreSQL via `DJANGO_DATABASE_URL`. Exact versions are in `uv.lock`.

## Quickstart

Requires [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/kneeraazon404/flexy-lite.git
cd flexy-lite
uv sync --frozen
export DJANGO_DEBUG=true      # local work only; the secret key falls back to a dev value
uv run python manage.py migrate
uv run python manage.py seed_store    # 2,000 products, stores, delivery areas and coupons
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

The app reads real environment variables (it does not load `.env` itself); `.env.example` lists the names.

## The product range

`seed_store` reads `products/catalogue/shelves/`, one text file per aisle. Each line is a product with its variants, sizes and prices:

```
Wai Wai | Instant Noodles, {Chicken, Vegetable} | 75 g=25, 5 x 75 g=120 | packet red gold
```

Running it again adds only what is missing, so staff changes to prices and stock are kept. `seed_store --refresh` resets the seeded products to the files.

**The seeded data is sample data.** Prices, stock, offers, stores, opening hours, delivery fees and coupons are made up for the demo, and brand names belong to their owners. Replace them before real use. Alcohol and tobacco are left out because selling them needs an age check.

Pictures are drawings from one SVG file, coloured per product. Upload an image on the product form to replace one.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `DJANGO_SECRET_KEY` | required unless `DJANGO_DEBUG=true` | startup fails without it in production |
| `DJANGO_DEBUG` | `false` | debug mode |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` | comma-separated hosts |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | empty | comma-separated origins |
| `DJANGO_DATABASE_URL` | local SQLite file | any dj-database-url URL |
| `DJANGO_EMAIL_*` | console backend | SMTP settings |

When `DJANGO_DEBUG=false` the app enables HTTPS redirect, secure cookies and HSTS.

## Testing

```bash
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
```

The tests cover the catalogue, storefront, cart, checkout, orders, inventory and accounts. They use `martstore.settings_test` (in-memory SQLite, temporary media); set `TEST_DATABASE_URL` to run them on PostgreSQL. CI: `.github/workflows/ci.yml`.

## Project structure

```
martstore/               settings, root URLs, WSGI/ASGI, static files
products/                the range and the shop floor
  catalogue/             parser and one text file per aisle
  management/commands/   seed_store
  views/                 storefront, account, inventory
orders/                  cart, pricing, checkout, orders, points
users/                   accounts and profiles
templates/
  store/  orders/  staff/  partials/
```

## Deployment

`Procfile` runs `gunicorn martstore.wsgi:application`. Set `DJANGO_DEBUG=false`, a strong `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` and `DJANGO_DATABASE_URL`, then run `migrate` and `collectstatic --noinput`.

The Python package was renamed from `flexylite` to `martstore`. A host that sets `DJANGO_SETTINGS_MODULE=flexylite.settings` or starts `flexylite.wsgi` must be updated.

## License

MIT. See `LICENSE`.
