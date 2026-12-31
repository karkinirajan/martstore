# 6. Configuration

Settings come from environment variables. With Docker they are in `deploy/production.env`.

| Variable | Default | Purpose |
|---|---|---|
| `DJANGO_SECRET_KEY` | none | needed unless debugging |
| `DJANGO_DEBUG` | `false` | local work only |
| `MARTSUMMIT_DOMAIN` | `localhost` when debugging | the platform's domain; needed in production |
| `MARTSUMMIT_PORT` | `:8000` when debugging | added to addresses, for local work |
| `MARTSUMMIT_SERVER_IP` | empty | shown to owners connecting a domain; without it they get a CNAME record |
| `MARTSUMMIT_SUPPORT_EMAIL` | empty | shown on the site; receives messages |
| `MARTSUMMIT_SUPPORT_PHONE`, `MARTSUMMIT_ADDRESS` | empty | shown on the site |
| `MARTSUMMIT_GOOGLE_VERIFICATION` | empty | Search Console code for the platform |
| `DJANGO_ALLOWED_HOSTS` | empty | extra hosts that show the platform |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | empty | rarely needed |
| `DJANGO_DATABASE_URL` | local SQLite file | use PostgreSQL in production |
| `DJANGO_EMAIL_BACKEND` | prints to the terminal | set to the SMTP backend to send |
| `DJANGO_EMAIL_HOST`, `_PORT`, `_USE_TLS`, `_HOST_USER`, `_HOST_PASSWORD` | port 587 with TLS | SMTP |
| `DJANGO_DEFAULT_FROM_EMAIL` | `no-reply@<domain>` | the sender |
| `PAYMENTS_LIVE` | `false` | `true` uses the gateways' real sites |
| `ESEWA_PRODUCT_CODE`, `ESEWA_SECRET_KEY` | empty | eSewa is offered when both are set |
| `KHALTI_SECRET_KEY` | empty | Khalti is offered when set |
| `DJANGO_LOG_LEVEL` | `INFO` | |

With `DJANGO_DEBUG=false` the app also forces HTTPS, secure cookies and HSTS, and keeps sign-in limits in the database, which needs `manage.py createcachetable` once.
