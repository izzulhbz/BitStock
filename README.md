# bright-current

Warehouse fulfilment backend for an electronics parts shop: one Django project with two modules, run as a JSON API on MySQL 8.

- **Inventory** (Module 2) covers the catalogue, stock, receiving, suppliers and purchase orders. See its [class diagram](docs/design/inventory-class-diagram.png).
- **Orders** (Module 1) covers customers, checkout, pick and pack, shipping, notifications, and returns and refunds. See its [class diagram](docs/design/orders-class-diagram.png).

Orders reaches stock only through the contracts in `contracts/`. It never uses Inventory's tables.

## Run it

Needs Python 3.12+ and Docker Desktop.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
docker compose up -d                      # MySQL 8 on port 3307
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py seed_demo  # demo users, stock and orders (add --reset to start over)
.venv\Scripts\python manage.py runserver
```

The API is at `http://127.0.0.1:8000/api/`. The Django admin is at `/admin/` (log in as `manager` or `ops`).

Run the tests (82 tests, run against MySQL):

```powershell
.venv\Scripts\python manage.py test inventory orders
```

## Demo users

The password for every user is `DEMO_PASSWORD` from `.env`.

| User | Role | Module |
|---|---|---|
| `manager` | Inventory Manager | Inventory |
| `staff` | Warehouse Staff (picks, packs, ships) | both |
| `sales` | Sales Staff (in-store orders) | Orders |
| `service` | Customer Service Staff (returns) | Orders |
| `ops` | Operations Manager | Orders |
| `alice@example.com`, `bob@example.com` | Customer | Orders |

`seed_demo` leaves the orders at different steps so you can try each part:

| Order | Customer | State |
|---|---|---|
| 100001 | alice | Delivered. Return RMA-00001 is waiting at stage 3, Refund. |
| 100002 | alice | Paid, in the pick queue. |
| 100003 | bob | Picked and packed (parcel 2). Book a courier next. |
| 100004 | alice | Holds every Raspberry Pi 5 8GB. |
| 100005 | bob | Back-ordered. Cancel 100004 and this order is reserved automatically. |
| 100006 | walk-in | Collected in store. |

## Postman

1. Import [docs/postman/bright-current.postman_collection.json](docs/postman/bright-current.postman_collection.json).
2. Open the collection's **Variables** and set `password` to the `DEMO_PASSWORD` value in your `.env`.
3. Send **Inventory → 0. Who am I → Me (staff)** to check the login works.

Auth is HTTP Basic. Each request already uses the right demo user.

The **Orders** folders are meant to run top to bottom on fresh seed data (**Run collection** works). Requests save the IDs they create, such as `newOrderNo`, `pickListId` and `parcelId`, into collection variables for later requests. Run `seed_demo --reset` before running the folders again.

Simulated outside systems:
- **Payments.** The fake gateway accepts any `payment_token` except two. `tok_decline` is declined (402), and `tok_unavailable` simulates an outage (502).
- **Couriers.** DHL, Parcelforce and the local van are simulated. `POST /couriers/<code>/outage/` takes one down so you can try a failed booking. `POST /tracking/` stands in for each courier's tracking webhook.
- **Email and SMS.** Messages are logged with masked contact details and are never sent. `GET /notifications/` shows the log.

## Layout

```
common/               shared kernel: domain errors, role names, JSON API plumbing
contracts/            the seam between the modules: ABCs + frozen DTOs
inventory/            Module 2 (see its class diagram)
orders/
  models.py           entities (Customer, Order, OrderLine, PickList, Parcel, ReturnLine, Refund, ...)
  enums.py, dtos.py   enumerations and read-only data
  pricing.py          GST, rounding and delivery-date rules
  events.py           OrderEventPublisher (Observer)
  gateways/           ports + simulated adapters: payment, couriers (Adapter + Strategy), notifiers
  repositories/       interfaces.py (ABCs) and django_repos.py (ORM)
  services/           one control class per feature
  container.py        composition root; subscribes Orders to Inventory's stock events
  views/              boundary classes: JSON API, roles, record isolation
  management/commands/seed_orders.py   (run by seed_demo)
  tests/
```

## Orders endpoints

| Feature | Endpoints |
|---|---|
| Customers | `POST /customers/register/` (no login needed), `GET/PATCH /customers/me/`, `POST /customers/me/close/`, `POST /customers/me/addresses/`, `PATCH/DELETE /customers/me/addresses/<id>/`, `POST .../<id>/default/`, `GET/PUT /customers/me/preferences/`. Staff: `GET /customers/?q=`, `GET /customers/<customer_id>/`, `POST /customers/walk-in/`, `POST /customers/<customer_id>/addresses/` |
| Shop | `GET /shop/catalogue/` (no login needed), `GET /shop/basket/?delivery_method=`, `POST /shop/basket/lines/`, `PATCH/DELETE /shop/basket/lines/<sku>/`, `POST /shop/checkout/`. Sales: `POST /shop/in-store/quote/`, `POST /shop/in-store/orders/` |
| Orders | `GET /orders/` (staff filter by `order_no`, `customer_id` or `status`), `GET /orders/<order_no>/`, `POST /orders/<order_no>/cancel/`, `POST /orders/<order_no>/lines/<n>/cancel/` |
| Pick and pack | `GET /pick-queue/`, `POST /pick-lists/`, `GET /pick-lists/<id>/`, `POST /pick-lines/<id>/confirm/`, `short/` and `put-back/`, `GET /put-backs/`, `POST /orders/<order_no>/parcels/` |
| Shipping | `GET /couriers/`, `POST /couriers/<code>/outage/`, `GET /parcels/<id>/`, `GET /parcels/<id>/couriers/`, `POST /parcels/<id>/book/` and `collected/`, `POST /tracking/`, `POST /late-orders/flag/` |
| Notifications | `GET /customers/me/notifications/`, `GET /notifications/`, `POST /notifications/digests/` |
| Returns | `GET/POST /returns/`, `GET /returns/<return_no>/`, `GET /returns/reprice-queue/`, `POST /return-lines/<id>/receive/`, `inspect/`, `unfit/`, `refund/`, `repackage/` and `restock/`, `POST /refunds/<id>/approve/` and `retry/` |
| Reports | `GET /orders-dashboard/`, `GET /orders-reports/<name>/`, `GET /orders-reports/<name>/csv/`. Report names: `orders_by_status`, `late_orders`, `courier_performance` (`?start=&end=`), `returns_summary` |

A customer only sees their own account, orders and returns. Asking for anyone else's gets 404.

## Inventory endpoints

| Feature | Endpoints |
|---|---|
| Catalogue | `GET/POST /products/`, `GET/PATCH /products/<id>/`, `POST /products/<id>/skus/`, `POST /products/<id>/deactivate/`, `GET/PATCH /skus/<code>/`, `POST /skus/<code>/deactivate/` |
| Stock | `GET /skus/<code>/stock/`, `GET /skus/<code>/movements/`, `POST /stock-units/<ref>/quarantine/` |
| Receiving | `POST /purchase-orders/<id>/receive/`, `POST /stock-units/<ref>/move/` |
| Adjustments | `POST /stock-units/<ref>/adjust/`, `POST /cycle-counts/`, `GET /cycle-counts/<id>/`, `POST /cycle-counts/<id>/lines/`, `POST /cycle-counts/<id>/submit/`, `POST /cycle-counts/<id>/approve/` |
| Suppliers | `GET/POST /suppliers/`, `GET/PATCH /suppliers/<id>/`, `POST /suppliers/<id>/deactivate/`, `POST /suppliers/<id>/skus/`, `POST /suppliers/<id>/skus/<code>/preferred/` |
| Purchase orders | `GET/POST /purchase-orders/`, `GET /purchase-orders/<id>/`, `GET /purchase-orders/low-stock/`, `POST /purchase-orders/suggest/`, `POST /purchase-orders/<id>/approve/`, `send/` and `cancel/` |
| Reports | `GET /dashboard/`, `GET /reports/<name>/`, `GET /reports/<name>/csv/`. Report names: `stock_levels`, `low_stock`, `slow_moving`, `ageing`, `lead_times` |
| Contracts | `/orders-sim/...`: catalogue, available, reserve, release, commit, allocations, returns, events. Each endpoint calls one contract method directly, for trying the contracts by hand. |

## Errors

Errors come back as JSON (`{"error": "...", "field": "..."}`), with these status codes:

| Code | Meaning |
|---|---|
| 400 | Invalid input |
| 401 | Not logged in |
| 402 | Payment declined |
| 403 | Wrong role |
| 404 | Not found, or not yours |
| 409 | Business rule conflict (for example a shortfall at checkout, which lists `shortfalls`) |
| 502 | A courier or the payment provider failed; retry |

## Settings

Set these in `.env`. The defaults are shown.

| Setting | Default | Rule |
|---|---|---|
| `ORDERS_GST_RATE` | `0.09` | Singapore GST |
| `ORDERS_REFUND_APPROVAL_LIMIT` | `500` | BR-06: larger refunds need an Operations Manager |
| `ORDERS_RETURN_WINDOW_DAYS` | `30` | BR-05 |
| `ORDERS_NEXT_DAY_CUTOFF_HOUR` | `14` | BR-04, Singapore time |

The delivery charges per method and weight band are placeholders in `orders/defaults.py` until the real rates are agreed.
