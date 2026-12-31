# 4. Running the platform

The admin is at `https://<domain>/admin/`, for superusers only.

| Task | Where |
|---|---|
| Change prices or limits | **Plans**. An empty limit means no limit. |
| Take a plan off sale | **Plans**, untick *is active* |
| Give a store free use | **Stores**, tick *is complimentary* |
| Close a store | **Stores**, tick *is suspended* |
| Record cash or a bank transfer | **Payments → Add**. This starts the plan at once. |
| Read messages | **Enquiries** |
| Help inside a store | **Stores**, press *Enter* beside it. Superusers cannot log in on a store's own address, because its owner controls that domain. |

Payments cannot be edited or deleted. If a gateway is down when an owner returns, the payment stays *started* and `run_billing` asks again every hour for seven days.

Changing a store's address in the admin breaks its old links; the old address does not redirect.

## Refunds

Refunds are made in the gateway's own merchant panel. Then change *paid until* on the store.
