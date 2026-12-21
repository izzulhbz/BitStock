# BitStock

Warehouse fulfilment backend for BitStock, a computer parts and peripherals shop in Singapore: one Django project with two modules, run as a JSON API on MySQL 8.

- **Inventory** (Module 2) covers the catalogue, stock, receiving, suppliers and purchase orders.
- **Orders** (Module 1) covers customers, checkout, pick and pack, shipping, notifications, and returns and refunds.

Orders reaches stock only through the contracts in `contracts/`. It never uses Inventory's tables.

An [MCP server](#mcp-server-for-ai-clients) offers both modules to AI clients as tools. The [staff assistant](#staff-assistant) uses those tools inside the app.

One [class diagram](docs/design/class-diagram.png) shows both modules, with the contracts between them. To edit it, open [class-diagram.drawio](docs/design/class-diagram.drawio) in draw.io. To redraw it after a model change, run `python docs/design/class_diagram.py docs/design`.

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

Run the tests (run against MySQL):

```powershell
.venv\Scripts\python manage.py test
```

## Web store (frontend)

React + TypeScript + Vite in `frontend/`, plain CSS with the design tokens in `frontend/src/styles/tokens.css`. Needs Node 20+. Start the API first, then:

```powershell
npm --prefix frontend install
npm --prefix frontend run dev            # http://localhost:5173, proxies /api to :8000
npm --prefix frontend run build          # type-check and production build
```

Set `API_URL` to point the proxy at another API. Customers sign in with their email. Warehouse staff (`staff`, `manager`) get the stock table at `/staff/inventory`. On a staff order page (`/staff/orders/<order_no>`), Warehouse Staff and Operations Managers pick, pack, book a courier and hand the parcel over; the courier's tracking updates are simulated with buttons there. Checkout uses the test payment gateway, so pick "Test card, declined" to try a declined payment.

| Folder | Holds |
|---|---|
| `src/api/` | the one HTTP client, endpoint wrappers and response types |
| `src/state/` | sign-in, catalogue and cart providers |
| `src/components/` | shared UI: header, mega menu, footer, product card, stock status, qty stepper, overlays |
| `src/pages/` | one file per page; `pages/staff/` for staff views |
| `src/lib/` | formatting, navigation keywords and display rules |

## MCP server (for AI clients)

`mcp_server/` lets an AI client that speaks the [Model Context Protocol](https://modelcontextprotocol.io) look up products, stock and orders, and draft purchase orders. It is a boundary like the JSON views: it calls the same services, so the same business rules apply.

| Tool | Does | Roles |
|---|---|---|
| `search_catalogue` | Products on sale, with price, specs and availability | any staff |
| `get_stock` | On hand, reserved, available and quarantined for one SKU | Inventory Manager, Warehouse Staff |
| `list_low_stock` | SKUs to reorder, and what is already on order | Inventory Manager, Warehouse Staff |
| `get_supplier_options` | Who sells a SKU, with cost, lead time and the recommended supplier | Inventory Manager, Warehouse Staff |
| `list_purchase_orders` | Purchase orders, optionally by status | Inventory Manager, Warehouse Staff |
| `draft_purchase_order` | Creates a **draft**; the only tool that writes | Inventory Manager, Warehouse Staff |
| `list_orders` | Customer orders, newest first, optionally by status | any staff |
| `get_order_progress` | One order's status, lines and parcels | any staff |
| `list_late_orders` | Open orders past their promised date | Operations Manager |

- **A person stays in charge.** There is no tool to approve, send or cancel a purchase order. That is done on the Restock page.
- **It acts as one staff user**, named with `--user`. Their roles decide which tools are offered, and are checked again on every call.
- **No customer names, contact details or addresses** are returned.
- **It runs on this computer only**, over stdin and stdout. There is no password, because whoever starts it can already read the database settings in `.env`. Serving it over the network would need token sign-in first.

To add it to Claude Code, for example (start MySQL first):

```powershell
claude mcp add bitstock -- "$PWD\.venv\Scripts\python.exe" "$PWD\manage.py" run_mcp_server --user staff
```

Other clients take the same command and arguments in their own settings. To add a tool, write a method with `@tool(...)` on a class in `mcp_server/tools/`; its docstring and type hints become the tool's description and schema.

## Staff assistant

A chat bubble in the bottom right corner of every staff page lets staff ask Claude about products, stock, suppliers, purchase orders and customer orders. Ask it to restock and it lists low stock, compares suppliers, drafts the purchase orders and explains why. A person then reviews and sends the drafts on the Restock page.

To turn it on, make an API key at [platform.claude.com](https://platform.claude.com), set a spending limit there, and add the key to `.env`. Then run `manage.py migrate` and restart the server. Without a key the chat says it is not set up, and everything else works.

| Setting | Meaning |
|---|---|
| `ANTHROPIC_API_KEY` | Turns the assistant on. Never commit it. |
| `ASSISTANT_MODEL` | Which Claude model to use. Default: `claude-opus-5-5`. |

How a question is answered:

1. `POST /api/assistant/turns/` records the question, starts work in a background thread and answers at once.
2. The agent sends Claude the question with the last 10 questions and answers of that chat, runs the tools Claude calls, sends back the results, and repeats until Claude answers.
3. The page polls `GET /api/assistant/turns/<id>/` and shows each step as it happens.

What keeps it safe:

- **Drafting a purchase order is its only change.** It has no tool that approves, sends or cancels, or that changes stock or customer orders, whatever Claude is told.
- **It acts as the person asking**, with their roles and the same business rules. Sales staff, for example, cannot get supplier costs from it.
- **Chats are private** to the staff member who had them.
- **It cannot run away.** For each question: 15 turns and 5 minutes. For each person: one question at a time and 30 an hour. For everyone together: 100 an hour.
- **After a failure** it still shows the drafts it had made.
- **What Claude sees:** the chat, SKUs, prices, stock, suppliers, costs, purchase orders, and order numbers with their status and items. The tools return no customer names or contact details, but whatever staff type is sent too.

## CI/CD

GitHub Actions runs [`.github/workflows/ci.yml`](.github/workflows/ci.yml) on every push and pull request to `main`. You can also start it by hand from the Actions tab. It has two jobs, which run in parallel:

- **Backend:** Python 3.13 with a MySQL 8 service. It runs `manage.py check`, checks that no migration is missing, then runs the full test suite.
- **Frontend:** Node 22. It runs `npm ci` and `npm run build` (type-check plus Vite build).

On `main`, once both pass, a third job, **Deploy**, connects to the EC2 server over SSH, pulls the new code and rebuilds the Docker stack, then checks `/api/health/`. It stays off until the `DEPLOY_HOST` repository variable is set. The built store (`frontend/dist`) is also kept as the `bitstock-web-<commit>` artifact for 14 days. The test jobs use their own throwaway database password and secret key. A newer push to a pull request cancels the run still going; runs on `main` queue instead, so a deploy is never stopped halfway.

Production is one server running MySQL, the API (Gunicorn) and Nginx (the store and HTTPS) in Docker: see [docs/deploy.md](docs/deploy.md) for the setup.

To match CI before pushing:

```powershell
.venv\Scripts\python manage.py makemigrations --check --dry-run
.venv\Scripts\python manage.py test --noinput
npm --prefix frontend run build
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

`seed_demo` loads a small computer-parts range: 12 products (18 SKUs) under three top-level types. Components holds processors, graphics cards, memory, storage and power supplies. Peripherals holds monitors, keyboards and mice. Accessories holds cables and thermal paste. Each type has spec fields to filter on, such as `vram_gb` for graphics cards or `wireless` for mice. The `USBC-2M-WHT` cable has no stock yet: its purchase order from the new supplier is still waiting for approval.

It also leaves orders at different steps so you can try each part:

| Order | Customer | Items | State |
|---|---|---|---|
| 100001 | alice | 2 RTX 4060 Ti 8GB, 2 thermal paste | Delivered. Return RMA-00001 (one card, faulty) is waiting at stage 3, Refund. |
| 100002 | alice | Dell 27 monitor, MX Master 3S mouse | Paid, in the pick queue. |
| 100003 | bob | 3 USB-C cables | Picked and packed (parcel 2). Book a courier next. |
| 100004 | alice | 4 RTX 4060 Ti 16GB | Holds every 16GB card in stock. |
| 100005 | bob | 1 RTX 4060 Ti 16GB | Back-ordered. Cancel 100004 and this order is reserved automatically. |
| 100006 | walk-in | Thermal paste, USB-C cable | Collected in store. |

## Postman

1. Import [docs/postman/bitstock.postman_collection.json](docs/postman/bitstock.postman_collection.json).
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
inventory/            Module 2 (see the class diagram)
mcp_server/           tools for AI clients, on top of both modules' services
  tools/              one class per area: catalogue, restock, orders
  results.py          what the tools return (also their output schemas)
  registry.py         @tool, and what a request gives a view: role check, error mapping, database connection
  caller.py           the staff user the server acts as
  container.py        composition root: builds the server
  management/commands/run_mcp_server.py
assistant/            staff chat with Claude, through the MCP server's tools
  agent.py            the loop: ask the model, run its tools, repeat; and its limits
  chat_model.py       ChatModel interface, and ClaudeModel behind it
  prompt.py, report.py  what Claude is told, and the shape of its answer
  services.py         starting, following and recording runs
  models.py           AgentRun
  background.py       runs the work in a thread
  views.py, urls.py, container.py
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
| Shop | No login needed: `GET /shop/catalogue/`, `GET /shop/product-types/`, `GET /shop/brands/`. `GET /shop/basket/?delivery_method=`, `POST /shop/basket/lines/`, `PATCH/DELETE /shop/basket/lines/<sku>/`, `POST /shop/checkout/`. Sales: `POST /shop/in-store/quote/`, `POST /shop/in-store/orders/` |
| Orders | `GET /orders/` (staff filter by `order_no`, `customer_id` or `status`), `GET /orders/<order_no>/`, `POST /orders/<order_no>/cancel/`, `POST /orders/<order_no>/lines/<n>/cancel/` |
| Pick and pack | `GET /pick-queue/`, `POST /pick-lists/`, `GET /pick-lists/<id>/`, `POST /pick-lines/<id>/confirm/`, `short/` and `put-back/`, `GET /put-backs/`, `POST /orders/<order_no>/parcels/` |
| Shipping | `GET /couriers/`, `POST /couriers/<code>/outage/`, `GET /parcels/<id>/`, `GET /parcels/<id>/couriers/`, `POST /parcels/<id>/book/` and `collected/`, `POST /tracking/`, `POST /late-orders/flag/` |
| Notifications | `GET /customers/me/notifications/`, `GET /notifications/`, `POST /notifications/digests/` |
| Returns | `GET/POST /returns/`, `GET /returns/<return_no>/`, `GET /returns/reprice-queue/`, `POST /return-lines/<id>/receive/`, `inspect/`, `unfit/`, `refund/`, `repackage/` and `restock/`, `POST /refunds/<id>/approve/` and `retry/` |
| Reports | `GET /orders-dashboard/`, `GET /orders-reports/<name>/`, `GET /orders-reports/<name>/csv/`. Report names: `orders_by_status`, `late_orders`, `courier_performance` (`?start=&end=`), `returns_summary` |

A customer only sees their own account, orders and returns. Asking for anyone else's gets 404.

### Catalogue search

`GET /shop/catalogue/` and `GET /products/` take the same filters:

| Parameter | Matches |
|---|---|
| `q` | Every word must appear in the SKU code, product name, brand or type name. |
| `type` | A product type slug, and every type below it (`components` includes `graphics-cards`). |
| `brand` | A brand name, ignoring case. |
| `spec.<key>` | A spec value. Repeat the parameter or separate values with commas to match any of them (`spec.vram_gb=12,16`). Different keys must all match. `16` matches `16`, and `yes` matches a yes-or-no spec. |

`GET /shop/product-types/` lists each type, parents first, with its spec fields (inherited ones included). Fields marked `filterable` are the ones worth offering as filters.

## Inventory endpoints

| Feature | Endpoints |
|---|---|
| Catalogue | `GET/POST /products/`, `GET/POST /product-types/`, `GET/POST /brands/`, `GET/PATCH /products/<id>/`, `POST /products/<id>/skus/`, `POST /products/<id>/deactivate/`, `GET/PATCH /skus/<code>/`, `POST /skus/<code>/deactivate/` |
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
