# Atlas Shop

A deliberately small fictional commerce service for demonstrating codebase retrieval.
Orders reserve inventory, calculate a total in integer cents, then charge a payment gateway.
Failed payments release the inventory reservation. Order IDs make checkout idempotent.
Money is represented as integer cents; all products use USD.

## Architecture
`shop/orders.py` coordinates `shop/inventory.py`, `shop/pricing.py`, and `shop/payments.py`.
`shop/api.py` exposes the service facade. `shop/cache.py` is an independent TTL cache.
The payment gateway and inventory are in-memory examples; this is not a deployable commerce backend.
