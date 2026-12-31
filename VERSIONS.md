# Versions

## 0.2.0: MartSummit

One supermarket became a platform where every mart has its own store.

### Upgrading from the single shop

1. Back up the database and `media/`.
2. On the host, set `DJANGO_SETTINGS_MODULE` to `martsummit.settings` and start `martsummit.wsgi`.
3. Set `MARTSUMMIT_DOMAIN`, and point `*.<domain>` at the server.
4. Run `migrate` and `seed_plans`.

The migration puts everything in the old shop into one free store at `martsummit-store.<domain>`. Superusers become its owners, and users marked *staff* become its staff. The main domain then shows the platform. Everyone has to log in again once, and unfinished carts are emptied.
