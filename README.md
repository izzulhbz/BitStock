# bright-current

Warehouse fulfilment backend for an electronics parts shop. This is Module 2 (Inventory): a Django JSON API on MySQL 8, built from the class diagram in [docs/design](docs/design/inventory-class-diagram.png).

## Run it

Needs Python 3.12+ and Docker Desktop.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
docker compose up -d                      # MySQL 8 on port 3307
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py seed_demo  # demo users and stock (add --reset to start over)
.venv\Scripts\python manage.py runserver
```

The API is at `http://127.0.0.1:8000/api/`. The Django admin is at `/admin/` (log in as `manager`).

Run the tests (32 tests, run against MySQL):

```powershell
.venv\Scripts\python manage.py test inventory
```

## Postman

1. Import [docs/postman/bright-current.postman_collection.json](docs/postman/bright-current.postman_collection.json).
2. Open the collection's **Variables** and set `password` to the `DEMO_PASSWORD` value in your `.env`.
3. Send **0. Who am I → Me (staff)** to check the login works.

Auth is HTTP Basic. There are two demo users:
- `staff`: Warehouse Staff. This is the collection default.
- `manager`: Inventory Manager. Requests that need a manager already use this user.

IDs such as `poId`, `lineId`, `unitRef` and `countId` are collection variables. Read the real values from a list or detail response, then set the variables.

## Layout

```
contracts/            seam the Orders module uses: ABCs + frozen DTOs
inventory/
  models.py           entities (Product, Sku, StockUnit → BatchStock / SerialisedStock, ...)
  enums.py            enumerations
  handling.py         HandlingRule strategy per product category
  repositories/       interfaces.py (ABCs) and django_repos.py (ORM)
  services/           one control class per feature
  events.py           StockEventPublisher (Observer) + in-memory stand-in for Orders
  container.py        composition root: wires services to repositories
  views/              boundary classes: JSON API, roles, error mapping
  management/commands/seed_demo.py
  tests/
```

## Endpoints

| Feature | Endpoints |
|---|---|
| Catalogue | `GET/POST /products/`, `GET/PATCH /products/<id>/`, `POST /products/<id>/skus/`, `POST /products/<id>/deactivate/`, `GET/PATCH /skus/<code>/`, `POST /skus/<code>/deactivate/` |
| Stock | `GET /skus/<code>/stock/`, `GET /skus/<code>/movements/`, `POST /stock-units/<ref>/quarantine/` |
| Receiving | `POST /purchase-orders/<id>/receive/`, `POST /stock-units/<ref>/move/` |
| Adjustments | `POST /stock-units/<ref>/adjust/`, `POST /cycle-counts/`, `GET /cycle-counts/<id>/`, `POST /cycle-counts/<id>/lines/`, `POST /cycle-counts/<id>/submit/`, `POST /cycle-counts/<id>/approve/` |
| Suppliers | `GET/POST /suppliers/`, `GET/PATCH /suppliers/<id>/`, `POST /suppliers/<id>/deactivate/`, `POST /suppliers/<id>/skus/`, `POST /suppliers/<id>/skus/<code>/preferred/` |
| Purchase orders | `GET/POST /purchase-orders/`, `GET /purchase-orders/<id>/`, `GET /purchase-orders/low-stock/`, `POST /purchase-orders/suggest/`, `POST /purchase-orders/<id>/approve/`, `send/` and `cancel/` |
| Reports | `GET /dashboard/`, `GET /reports/<name>/`, `GET /reports/<name>/csv/`. Report names: `stock_levels`, `low_stock`, `slow_moving`, `ageing`, `lead_times` |
| Orders contracts | `/orders-sim/...`: catalogue, available, reserve, release, commit, returns, events. These stand in for Module 1 calling the contracts. |

Errors come back as JSON (`{"error": "...", "field": "..."}`), with these status codes:

| Code | Meaning |
|---|---|
| 400 | Invalid input |
| 401 | Not logged in |
| 403 | Wrong role |
| 404 | Not found |
| 409 | Business rule conflict |
