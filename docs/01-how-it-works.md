# 1. How it works

## The host chooses the site

| Address | Shows |
|---|---|
| `<domain>` | the platform: plans, sign-up, `/admin/` |
| `www.<domain>` | redirects to the platform |
| `<store>.<domain>` | that store: its shop, accounts and back office |
| a store's own verified domain | that store's shop; customers are sent here from the address above |
| anything else | 404 |

`stores.middleware.StoreMiddleware` runs first, finds the store and makes it current for the request. `ALLOWED_HOSTS` is open because this middleware is the check: it refuses every host it does not know.

## Keeping stores apart

All stores share one database. Products, orders and everything else a store owns carry a `store` column.

- `Model.objects` sees only the current store's rows. **With no current store it returns nothing and refuses to save.**
- `Model.all_stores` sees every row. Use it only in platform code, such as the admin.
- Commands and tests choose a store with `with use_store(store):`.

Names, SKUs and coupon codes belong to one store, so two stores can use the same ones. `stores/tests/test_isolation.py` covers this, and fails if a new model is added without being listed there.

## People

An account works everywhere on MartSummit. Orders, points and saved lists belong to one store. A login lasts on one address only. A link that works once, for 60 seconds, carries it from the platform to a store, or from the login page to a store's own domain.

A store's owner controls the traffic of their own domain, so nothing seen there may open another store:

- Logging in, accounts and the back office are only on the platform's addresses. `stores/addresses.py` lists those pages. They keep working if the domain breaks.
- A session works only on the address it began on.
- The link back to a store's own domain works only in the browser that left it to log in.
- Password-reset links always lead to the platform's domain.
- Changing a username or email needs the password.
- The team and superusers never get a session on a store's own domain.

| Role | Can |
|---|---|
| Staff | see products, handle orders |
| Manager | also change products, delivery, coupons, branches and settings |
| Owner | also manage the team, the domain and billing |

Roles are `Membership` rows. Django's `is_staff` flag is not used. A superuser has an owner's rights in every store.

## When a store is open

Customers can see a store that has a paid plan, or is marked complimentary, and is not suspended. A store stays open for three days after its plan ends. A closed store answers 503 and asks not to be indexed; its team can still use it.

## Payments

1. The owner picks a plan. A `Payment` row is saved as *started*.
2. The owner pays at eSewa or Khalti and comes back.
3. The server asks the gateway about the payment. What the browser says is ignored.
4. If the gateway confirms the same payment and amount, the plan starts. Doing this twice changes nothing.

`run_billing` does step 3 for owners who closed the page, so it must run every hour.
