# MartSummit

Online stores for marts and shops in Nepal and beyond. Each mart opens its own store, with its own web address, products, prices, orders, team, logo and colour.

![MartSummit](brand/social/share-card.png)

## What it does

**For a mart**

- A store at `name.<your domain>`, or on the mart's own domain with an automatic certificate.
- 18 departments in English and Nepali ready on day one, and a search that knows local words (`chamal`, `chiya`, `sabun`).
- Products by hand or by CSV, coupons, delivery areas with fees, branches for pickup, loyalty points, reviews and saved lists.
- Orders that move one step at a time, stock that follows them, and emails to the customer and the store.
- A team with three roles: staff, manager and owner.
- Its own currency and time zone.

**For the platform**

- A site that explains MartSummit, shows the plans and opens a store in one form.
- Subscriptions by month or year through eSewa and Khalti, each checked with the gateway's server.
- One admin for stores, plans, payments and messages.

**For search engines**

- A title, description, canonical address, share card and structured data for public pages, and a sitemap, robots file and app manifest for each store.

A mart's customers pay on delivery or pickup. MartSummit takes no payment from them.

## Quickstart

Requires [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/karkinirajan/martsummit.git
cd martsummit
uv sync --frozen
export DJANGO_DEBUG=true
uv run python manage.py migrate
uv run python manage.py seed_plans
uv run python manage.py seed_store      # a demonstration store with 2,000 products
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

| Address | What it is |
|---|---|
| <http://localhost:8000> | the MartSummit site, sign-up and `/admin/` |
| <http://demo.localhost:8000> | the demonstration store |

## Documentation

1. [How it works](docs/01-how-it-works.md)
2. [Development](docs/02-development.md)
3. [Running a store](docs/03-running-a-store.md)
4. [Running the platform](docs/04-running-the-platform.md)
5. [Deployment](docs/05-deployment.md)
6. [Configuration](docs/06-configuration.md)
7. [Search engines](docs/07-search-engines.md)
8. [Brand guide](docs/08-brand-guide.md)
9. [Launch checklist](docs/09-launch-checklist.md)

Changes and upgrade steps are in [VERSIONS.md](VERSIONS.md).

## License

MIT. See [LICENSE](LICENSE). Bootstrap and the Baloo 2 and Mukta fonts keep their own licences, in `martsummit/static/vendor/`.
