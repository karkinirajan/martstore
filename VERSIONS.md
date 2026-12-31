# Versions

## 0.2.0: MartSummit

One supermarket became a platform where every mart has its own store.

### Upgrading from MartStore

1. Back up the database and `media/`.
2. Change `martstore` to `martsummit` in the host's `DJANGO_SETTINGS_MODULE` and start command.
3. Set `MARTSUMMIT_DOMAIN`, and point `*.<domain>` at the server.
4. Run `migrate` and `seed_plans`.

The migration puts everything in the old shop into one free store at `martstore.<domain>`. Superusers become its owners, and users marked *staff* become its staff. The main domain then shows the platform. Everyone has to log in again once, and unfinished carts are emptied.

Everyone has to log in again on the store's new address.
