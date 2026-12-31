# 5. Deployment

## One server with Docker

You need a Linux server with Docker, ports 80 and 443 open, and a domain.

**1. DNS.** Point these at the server:

| Type | Name | Value |
|---|---|---|
| A | `@` | the server's address |
| A | `*` | the server's address |

**2. Settings.**

```bash
cp deploy/production.env.example deploy/production.env
chmod 600 deploy/production.env     # then fill it in
```

**3. Start.**

```bash
docker compose -f deploy/compose.yaml up -d --build
docker compose -f deploy/compose.yaml exec web python manage.py createsuperuser
```

This starts PostgreSQL, the app, the hourly billing job and Caddy. Migrations run before the app starts. Caddy gets a certificate on the first visit to each store, after asking the app whether it knows the name.

To update, get the new code and run the same `up -d --build`.

### Backups

Two things cannot be rebuilt: the database and the uploaded pictures. Copy both off the server every day.

```bash
docker compose -f deploy/compose.yaml exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > martsummit.dump
docker compose -f deploy/compose.yaml cp web:/app/media ./media-backup
```

Try restoring a copy before you need to.

## Another host

`Procfile` has the release and web commands. The host must also:

- send `*.<domain>` and stores' own domains to the app, with certificates for them;
- set `X-Forwarded-Proto`, and put the visitor's address last in `X-Forwarded-For`;
- serve `/media/` from storage that survives a restart;
- run `python manage.py run_billing` every hour.

## Health

`/internal/healthz` answers `ok` when the app can reach its database. Caddy keeps `/internal/` closed to the public.

## Moving from the single shop

See [VERSIONS.md](../VERSIONS.md).
