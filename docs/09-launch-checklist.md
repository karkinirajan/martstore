# 9. Launch checklist

These need a person, an account or a decision.

**Decide**

- [ ] Plan prices and limits. The seeded ones are proposals; change them in the admin.
- [ ] Whether you must register for VAT and what a receipt must show. The receipt email is not a tax invoice.

**Get**

- [ ] The domain, with `@` and `*` pointing at the server.
- [ ] An eSewa merchant code and key, and a Khalti live key.
- [ ] An SMTP account, with SPF, DKIM and DMARC records for the domain.
- [ ] A lawyer's review of the terms and the privacy notice. The pages are drafts.

**Set up**

- [ ] `deploy/production.env`, with a new secret key and database password.
- [ ] A superuser with a strong password.
- [ ] Daily backups, and one restore tried.
- [ ] A monitor that visits the home page and tells you when it fails.

**Try on the real domain**

- [ ] With `PAYMENTS_LIVE=false`: open a store and pay with each gateway's test account.
- [ ] Place an order; both emails arrive and are not marked as spam.
- [ ] Connect one custom domain and see its certificate.
- [ ] Set `PAYMENTS_LIVE=true`, pay for the cheapest plan with real money, and find it in the merchant panel.
