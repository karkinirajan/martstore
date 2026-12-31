# 2. Development

Set up as in the [README](../README.md#quickstart). Browsers send every `*.localhost` name to your own machine, so stores work without changing the hosts file. Emails are printed in the terminal.

## Commands

| Command | Does |
|---|---|
| `manage.py seed_plans` | adds the three starting plans; existing ones are left alone |
| `manage.py seed_store` | fills a demonstration store; `--store`, `--name` and `--refresh` change which and how |
| `manage.py run_billing` | settles open payments and sends plan reminders |

`seed_store` reads `products/catalogue/shelves/`, one text file per aisle. **Its prices, stock, offers and branches are made up**, and brand names belong to their owners.

## Tests

```bash
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
```

Tests use SQLite in memory. Set `TEST_DATABASE_URL` to run them on PostgreSQL; CI runs both. The `store` fixture in `conftest.py` makes a store current for every test.

## Where things live

```
martsummit/        settings, the two URL lists, security headers, static files
stores/            stores, hosts, roles, team, domains, SEO, limits
billing/           payments for plans: eSewa, Khalti, reminders
platform_site/     the MartSummit site and sign-up
products/          the range, the shop floor, inventory, CSV
orders/            cart, prices, checkout, orders, points
users/             accounts and profiles
templates/         platform/  store/  orders/  staff/  emails/  partials/
brand/             logo, icons, share cards and the script that draws them
deploy/            Docker Compose, Caddy, settings example
docs/              this documentation
```

`martsummit/urls.py` serves stores and `martsummit/platform_urls.py` serves the platform.

## Adding something a store owns

1. Inherit from `stores.scoping.StoreOwned`.
2. Put `store` in its unique constraints.
3. Add its name to the list in `stores/tests/test_isolation.py`.
