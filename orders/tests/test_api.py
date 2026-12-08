"""HTTP tests: public registration, roles, record isolation and the checkout flow through the JSON API."""
import base64

from django.core.cache import cache
from django.test import TestCase, override_settings

from inventory import container as inventory
from inventory.enums import TrackingMethod

from . import factories as f


def basic(username: str, password: str = f.PASSWORD) -> dict:
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return {"HTTP_AUTHORIZATION": f"Basic {token}"}


class OrdersApiTests(TestCase):
    def setUp(self):
        f.sku("RES", "0.50", weight_g=1)
        f.receive("RES", 100, "A-01-01-A")
        self.wh = basic(f.warehouse().username)
        self.cs = basic(f.service().username)
        self.ops = basic(f.ops().username)
        self.sales = basic(f.sales().username)

    def post(self, url, data, auth=None):
        return self.client.post(url, data, content_type="application/json", **(auth or {}))

    def register(self, email):
        r = self.post("/api/customers/register/", {
            "name": "Alice", "email": email, "phone": "+65 9000 0000", "password": "a-good-pass-2026",
            "address": {"line1": "1 Test Road", "postal_code": "123456"},
        })
        self.assertEqual(r.status_code, 201, r.content)
        return r.json(), basic(email, "a-good-pass-2026")

    def test_register_then_shop_and_checkout(self):
        me, auth = self.register("alice@example.com")
        self.assertEqual(self.client.get("/api/customers/me/", **auth).json()["customer_id"], me["customer_id"])
        self.assertEqual(self.client.get("/api/shop/catalogue/?q=RES").json()[0]["available"], 100)  # public

        r = self.post("/api/shop/basket/lines/", {"sku_code": "res", "qty": 10}, auth)
        self.assertEqual(r.status_code, 201)
        quote = self.client.get("/api/shop/basket/?delivery_method=ONE_WEEK", **auth).json()
        self.assertEqual((quote["subtotal"], quote["delivery_charge"], quote["total"]), ("5.00", "3.00", "8.72"))

        address_id = me["addresses"][0]["id"]
        r = self.post("/api/shop/checkout/", {"delivery_method": "ONE_WEEK", "address_id": address_id}, auth)
        self.assertEqual(r.status_code, 201, r.content)
        order = r.json()
        self.assertEqual((order["status"], order["total"]), ("PAID", "8.72"))
        self.assertEqual([o["order_no"] for o in self.client.get("/api/orders/", **auth).json()], [order["order_no"]])

        # Another customer gets 404, not 403 (NFR-SE-01); staff can look it up by customer ID.
        _, bob = self.register("bob@example.com")
        self.assertEqual(self.client.get(f"/api/orders/{order['order_no']}/", **bob).status_code, 404)
        r = self.client.get(f"/api/orders/?customer_id={me['customer_id']}", **self.cs)
        self.assertEqual(len(r.json()), 1)
        self.assertEqual(self.client.get("/api/pick-queue/", **self.wh).json()[0]["order_no"], order["order_no"])

        r = self.post(f"/api/orders/{order['order_no']}/cancel", {}, auth)  # no trailing slash works too
        self.assertEqual(r.json()["order"]["status"], "CANCELLED")

    def test_staff_see_an_orders_pick_lines_and_customers_do_not(self):
        me, auth = self.register("dave@example.com")
        self.post("/api/shop/basket/lines/", {"sku_code": "RES", "qty": 3}, auth)
        order = self.post("/api/shop/checkout/", {"delivery_method": "ONE_WEEK",
                                                  "address_id": me["addresses"][0]["id"]}, auth).json()
        url = f"/api/orders/{order['order_no']}/"
        self.assertEqual(self.client.get(url, **self.wh).json()["pick_lines"], [])

        r = self.post("/api/pick-lists/", {"order_nos": [order["order_no"]]}, self.wh)
        self.assertEqual(r.status_code, 201, r.content)
        staff_view = self.client.get(url, **self.wh).json()
        [pick] = staff_view["pick_lines"]
        self.assertEqual((pick["location_code"], pick["qty_to_pick"], pick["qty_picked"]), ("A-01-01-A", 3, 0))
        self.assertEqual(staff_view["lines"][0]["unit_weight_g"], 1)
        self.assertNotIn("pick_lines", self.client.get(url, **auth).json())

    def test_declined_card_is_402_and_shortfall_is_409(self):
        me, auth = self.register("carol@example.com")
        address_id = me["addresses"][0]["id"]
        self.post("/api/shop/basket/lines/", {"sku_code": "RES", "qty": 5}, auth)
        r = self.post("/api/shop/checkout/", {"delivery_method": "NEXT_DAY", "address_id": address_id,
                                              "payment_token": "tok_decline"}, auth)
        self.assertEqual(r.status_code, 402)
        self.client.patch("/api/shop/basket/lines/RES/", {"qty": 500}, content_type="application/json", **auth)
        r = self.post("/api/shop/checkout/", {"delivery_method": "NEXT_DAY", "address_id": address_id}, auth)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["shortfalls"][0]["shortfall"], 400)

    def test_roles(self):
        _, customer = self.register("dan@example.com")
        self.assertEqual(self.client.get("/api/orders/").status_code, 401)
        self.assertEqual(self.client.get("/api/pick-queue/", **customer).status_code, 403)
        self.assertEqual(self.client.get("/api/orders-dashboard/", **self.cs).status_code, 403)
        self.assertEqual(self.client.get("/api/orders-dashboard/", **self.ops).status_code, 200)
        # FR-OD-05: Customer Service sees the returns reports only.
        self.assertEqual(self.client.get("/api/orders-reports/returns_summary/", **self.cs).status_code, 200)
        self.assertEqual(self.client.get("/api/orders-reports/courier_performance/", **self.cs).status_code, 403)
        r = self.client.get("/api/orders-reports/courier_performance/csv/", **self.ops)
        self.assertEqual(r["Content-Type"], "text/csv")
        self.assertEqual(self.client.get("/api/orders-reports/nope/", **self.ops).status_code, 404)
        # Orders roles do not open Inventory endpoints, and Inventory roles keep working.
        self.assertEqual(self.client.get("/api/products/", **customer).status_code, 403)
        self.assertEqual(self.client.get("/api/products/", **self.wh).status_code, 200)

    def test_in_store_order_by_sales_staff(self):
        r = self.post("/api/customers/walk-in/", {"name": "Walk In", "phone": "+65 8000 0000"}, self.sales)
        self.assertEqual(r.status_code, 201)
        r = self.post("/api/shop/in-store/orders/", {"customer_id": r.json()["customer_id"], "collect_now": True,
                                                     "lines": [{"sku_code": "RES", "qty": 3}]}, self.sales)
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((r.json()["status"], r.json()["channel"]), ("DELIVERED", "IN_STORE"))
        self.assertEqual(self.post("/api/customers/walk-in/", {"name": "X", "phone": "1"}, self.wh).status_code, 403)

    def test_validation_errors_are_json(self):
        r = self.post("/api/customers/register/", {"name": "No Email"})
        self.assertEqual((r.status_code, r.json()["field"]), (400, "email"))
        r = self.post("/api/customers/register/", {
            "name": "Bad Postcode", "email": "e@example.com", "phone": "1", "password": "a-good-pass-2026",
            "address": {"line1": "x", "postal_code": "12"},
        })
        self.assertEqual(r.status_code, 400)
        self.assertIn("postal_code", r.json()["fields"])

    def _register_with(self, email, password):
        return self.post("/api/customers/register/", {
            "name": "Erin", "email": email, "phone": "+65 9000 0000", "password": password,
            "address": {"line1": "1 Test Road", "postal_code": "123456"},
        })

    def test_registration_needs_a_well_formed_email(self):
        for email in ("erin@", "erin@example", "erin example@test.com", "@example.com", "erin@@example.com"):
            r = self._register_with(email, "a-good-pass-2026")
            self.assertEqual((r.status_code, r.json()["field"]), (400, "email"), email)
        self.assertEqual(self._register_with("  Erin@Example.COM ", "a-good-pass-2026").json()["email"], "erin@example.com")

    def test_registration_password_rules(self):
        for password in ("short1!", "12345678901", "x" * 129, "password123"):
            r = self._register_with("frank@example.com", password)
            self.assertEqual((r.status_code, r.json()["field"]), (400, "password"), password)
        self.assertEqual(self._register_with("frank@example.com", "a-good-pass-2026").status_code, 201)

    def test_shop_filters_by_type_brand_and_specs(self):
        c = inventory.catalogue()
        c.create_type("monitors", "Monitors", spec_fields=[
            {"key": "refresh_hz", "label": "Refresh rate", "kind": "NUMBER", "unit": "Hz", "filterable": True}])
        c.create_brand("Dell")
        p = c.create_product("Dell 27in Monitor", "monitors", "Dell", "FRAGILE", {"refresh_hz": 144}, warranty_months=36)
        c.add_sku(p.pk, "MON-27", {}, 6000, "299.00", TrackingMethod.BATCH)

        rows = self.client.get("/api/shop/catalogue/?type=monitors&spec.refresh_hz=144").json()  # public
        self.assertEqual([r["code"] for r in rows], ["MON-27"])
        self.assertEqual((rows[0]["brand"], rows[0]["specs"], rows[0]["warranty_months"], rows[0]["available"]),
                         ("Dell", {"refresh_hz": 144}, 36, 0))
        self.assertEqual(self.client.get("/api/shop/catalogue/?brand=dell&spec.refresh_hz=60").json(), [])
        self.assertEqual(self.client.get("/api/shop/catalogue/?type=nope").status_code, 404)

        types = {t["slug"]: t for t in self.client.get("/api/shop/product-types/").json()}
        self.assertEqual(types["monitors"]["spec_fields"][0]["unit"], "Hz")
        self.assertEqual(self.client.get("/api/shop/brands/").json(), ["Dell"])

    def test_shop_says_what_sets_each_sku_apart(self):
        c = inventory.catalogue()
        c.create_type("graphics-cards", "Graphics cards", spec_fields=[
            {"key": "vram_gb", "label": "Memory", "kind": "NUMBER", "unit": "GB", "filterable": True},
            {"key": "length_mm", "label": "Length", "kind": "NUMBER", "unit": "mm", "filterable": False}])
        p = c.create_product("Ventus 2X", "graphics-cards", None, "FRAGILE", {"length_mm": 199})
        c.add_sku(p.pk, "GPU-8G", {"vram_gb": 8}, 1200, "439.00", TrackingMethod.SERIAL)
        c.add_sku(p.pk, "GPU-16G", {"vram_gb": 16}, 1250, "599.00", TrackingMethod.SERIAL)

        rows = {r["code"]: r for r in self.client.get("/api/shop/catalogue/?type=graphics-cards").json()}
        self.assertEqual(rows["GPU-16G"]["variant"], {"vram_gb": 16})
        self.assertEqual(rows["GPU-16G"]["specs"], {"length_mm": 199, "vram_gb": 16})
        self.assertEqual((rows["GPU-8G"]["name"], rows["GPU-8G"]["variant"]), ("Ventus 2X", {"vram_gb": 8}))



@override_settings(RATE_LIMIT_ENABLED=True, RATE_LIMITS={
    "login_user": (3, 900), "login_ip": (6, 900), "register_ip": (2, 3600)})
class RateLimitTests(TestCase):
    """Failed sign-ins and new accounts are limited per account and per IP address."""

    def setUp(self):
        cache.clear()
        self.user = f.service().username

    def tearDown(self):
        cache.clear()

    def me(self, username, password):
        return self.client.get("/api/orders/", **basic(username, password))

    def test_an_account_is_locked_after_repeated_wrong_passwords(self):
        for _ in range(3):
            self.assertEqual(self.me(self.user, "wrong-password").status_code, 401)
        r = self.me(self.user, f.PASSWORD)  # even the right password waits out the lock
        self.assertEqual(r.status_code, 429)
        self.assertIn("Too many sign-in attempts", r.json()["error"])
        self.assertGreater(int(r["Retry-After"]), 0)

    def test_a_good_sign_in_clears_the_count(self):
        for _ in range(2):
            self.me(self.user, "wrong-password")
        self.assertEqual(self.me(self.user, f.PASSWORD).status_code, 200)
        for _ in range(2):
            self.assertEqual(self.me(self.user, "wrong-password").status_code, 401)
        self.assertEqual(self.me(self.user, f.PASSWORD).status_code, 200)

    def test_one_address_trying_many_accounts_is_blocked(self):
        for n in range(6):
            self.assertEqual(self.me(f"nobody{n}@example.com", "guess").status_code, 401)
        self.assertEqual(self.me(self.user, f.PASSWORD).status_code, 429)
        # another address is not affected
        r = self.client.get("/api/orders/", REMOTE_ADDR="10.0.0.9", **basic(self.user, f.PASSWORD))
        self.assertEqual(r.status_code, 200)

    def test_behind_the_proxy_each_visitor_is_counted_by_their_own_address(self):
        def me_from(ip, username, password):
            # every request reaches Django from the proxy's address; the visitor's is in X-Real-IP
            return self.client.get("/api/orders/", REMOTE_ADDR="172.18.0.5", HTTP_X_REAL_IP=ip,
                                   **basic(username, password))
        with override_settings(BEHIND_PROXY=True):
            for n in range(6):
                me_from("203.0.113.7", f"nobody{n}@example.com", "guess")
            self.assertEqual(me_from("203.0.113.7", self.user, f.PASSWORD).status_code, 429)
            self.assertEqual(me_from("198.51.100.20", self.user, f.PASSWORD).status_code, 200)
        # without a proxy in front, the header is ignored: anyone could send it
        cache.clear()
        for n in range(6):
            me_from("203.0.113.7", f"nobody{n}@example.com", "guess")
        self.assertEqual(me_from("198.51.100.20", self.user, f.PASSWORD).status_code, 429)

    def test_registrations_are_limited_per_address(self):
        def register(n):
            return self.client.post("/api/customers/register/", {
                "name": "Gina", "email": f"gina{n}@example.com", "phone": "1", "password": "a-good-pass-2026",
                "address": {"line1": "1 Test Road", "postal_code": "123456"},
            }, content_type="application/json")
        self.assertEqual(register(1).status_code, 201)
        self.assertEqual(register(2).status_code, 201)
        r = register(3)
        self.assertEqual(r.status_code, 429)
        self.assertIn("Retry-After", r)
