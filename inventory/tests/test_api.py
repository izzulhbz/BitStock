"""HTTP tests: auth, roles and a full receive -> reserve -> ship flow through the JSON API."""
import base64

from django.test import TestCase

from inventory import container
from inventory.enums import TrustGroup

from . import factories as f


def basic(user) -> dict:
    token = base64.b64encode(f"{user.username}:{f.PASSWORD}".encode()).decode()
    return {"HTTP_AUTHORIZATION": f"Basic {token}"}


class ApiTests(TestCase):
    def setUp(self):
        self.manager = f.manager()
        self.staff = f.staff()
        self.m = basic(self.manager)
        self.s = basic(self.staff)

    def post(self, url, data, auth):
        return self.client.post(url, data, content_type="application/json", **auth)

    def test_auth_and_roles(self):
        self.assertEqual(self.client.get("/api/products/").status_code, 401)
        self.assertEqual(self.client.get("/api/products/", **self.s).status_code, 200)
        self.assertEqual(self.client.get("/api/dashboard/", **self.s).status_code, 403)
        self.assertEqual(self.client.get("/api/dashboard/", **self.m).status_code, 200)
        self.assertEqual(self.client.delete("/api/products/", **self.m).status_code, 405)

    def test_validation_errors_are_json(self):
        r = self.post("/api/products/", {"name": "X"}, self.m)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["field"], "type_slug")
        r = self.client.post("/api/products/", "not json", content_type="application/json", **self.m)
        self.assertEqual(r.status_code, 400)

    def test_full_flow(self):
        r = self.post("/api/product-types/", {"slug": "cables", "name": "Cables",
                                              "spec_fields": [{"key": "length_m", "label": "Length", "kind": "NUMBER", "unit": "m"}]}, self.m)
        self.assertEqual(r.status_code, 201, r.content)
        r = self.post(
            "/api/products/",
            {
                "name": "USB-C Cable",
                "type_slug": "cables",
                "category": "STANDARD",
                "specs": {"length_m": "1"},
                "skus": [
                    {"code": "USBC-1M", "variant": {"length_m": 1}, "unit_weight_g": 30, "unit_price": "4.90",
                     "tracking": "BATCH", "reorder_point": 5, "reorder_qty": 50}
                ],
            },
            self.m,
        )
        self.assertEqual(r.status_code, 201, r.content)

        r = self.post("/api/suppliers/", {"name": "QuickChip", "contact_email": "q@example.com",
                                          "lead_time_days": 3, "trust_group": "QUICK_TURNAROUND"}, self.m)
        supplier_id = r.json()["id"]
        self.assertEqual(self.post(f"/api/suppliers/{supplier_id}/skus/", {"sku_code": "USBC-1M", "unit_cost": "1.9"}, self.m).status_code, 201)

        r = self.post("/api/purchase-orders/", {"supplier_id": supplier_id, "lines": [{"sku_code": "USBC-1M", "qty": 20}]}, self.s)
        self.assertEqual(r.status_code, 201, r.content)
        po = r.json()
        self.assertEqual(self.post(f"/api/purchase-orders/{po['id']}/send/", {}, self.s).json()["status"], "SENT")

        r = self.post(f"/api/purchase-orders/{po['id']}/receive/",
                      {"line_id": po["lines"][0]["line_id"], "qty": 20, "location_code": "B-02-01-A", "batch_no": "UC1"}, self.s)
        self.assertEqual(r.status_code, 201, r.content)
        unit_ref = r.json()[0]["unit_ref"]

        r = self.post("/api/orders-sim/reservations/", {"order_line_ref": "ORD-1-1", "sku_code": "USBC-1M", "qty": 18}, self.s)
        self.assertEqual(r.json(), {"ok": True, "shortfall": 0})
        r = self.post("/api/orders-sim/reservations/", {"order_line_ref": "ORD-2-1", "sku_code": "USBC-1M", "qty": 5}, self.s)
        self.assertEqual((r.status_code, r.json()["shortfall"]), (409, 3))

        self.assertEqual(self.post("/api/orders-sim/reservations/ORD-1-1/commit/", {}, self.s).status_code, 200)
        summary = self.client.get("/api/skus/USBC-1M/stock/", **self.s).json()["summary"]
        self.assertEqual((summary["on_hand"], summary["available"]), (2, 2))

        r = self.post(f"/api/stock-units/{unit_ref}/move/", {"to_location_code": "B-02-02-A"}, self.s)
        self.assertEqual(r.json()["location_code"], "B-02-02-A")

        history = self.client.get("/api/skus/USBC-1M/movements/", **self.s).json()
        self.assertEqual([m["type"] for m in history], ["MOVE", "SHIP", "RESERVE", "RECEIPT"])

        low = self.client.get("/api/purchase-orders/low-stock/", **self.s).json()
        self.assertEqual(low[0]["sku_code"], "USBC-1M")
        csv = self.client.get("/api/reports/stock_levels/csv/", **self.m)
        self.assertEqual(csv["Content-Type"], "text/csv")

    def test_supplier_options_for_restocking(self):
        sku = f.batch_sku("RAM-16G")
        slow = f.supplier("SlowParts", TrustGroup.LONG_CREDIT, lead=14)
        quick = f.supplier("QuickChip", TrustGroup.QUICK_TURNAROUND, lead=3)
        fresh = f.supplier("NewCo", TrustGroup.NEW_UNTESTED, lead=2)
        suppliers = container.suppliers()
        suppliers.link_sku(slow.pk, sku.code, "30.00")
        suppliers.link_sku(quick.pk, sku.code, "34.00")
        suppliers.link_sku(fresh.pk, sku.code, "28.00")
        suppliers.set_preferred(slow.pk, sku.code)

        r = self.client.get(f"/api/skus/{sku.code}/suppliers/", **self.s)
        self.assertEqual(r.status_code, 200)
        rows = r.json()
        self.assertEqual([o["supplier"]["name"] for o in rows], ["NewCo", "QuickChip", "SlowParts"])  # fastest first
        self.assertEqual([o["supplier"]["name"] for o in rows if o["recommended"]], ["SlowParts"])  # preferred wins
        self.assertEqual(float(rows[2]["unit_cost"]), 30.0)

        # restock from the chosen supplier: the PO carries the product name and tracking for receiving
        r = self.post("/api/purchase-orders/", {"supplier_id": fresh.pk, "lines": [{"sku_code": sku.code, "qty": 10}]}, self.s)
        self.assertEqual(r.status_code, 201, r.content)
        po = r.json()
        self.assertTrue(po["needs_approval"])
        self.assertEqual((po["lines"][0]["product"], po["lines"][0]["tracking"]), (sku.product.name, sku.tracking))
        self.assertEqual(self.post(f"/api/purchase-orders/{po['id']}/send/", {}, self.s).status_code, 409)

        self.assertEqual(self.client.get("/api/skus/NOPE/suppliers/", **self.s).status_code, 404)

    def test_managing_suppliers(self):
        sku = f.batch_sku("FAN-120")
        r = self.post("/api/suppliers/", {"name": "CoolAir", "contact_email": "sales@coolair.example",
                                          "lead_time_days": 5, "trust_group": "LONG_CREDIT"}, self.m)
        self.assertEqual(r.status_code, 201, r.content)
        sid = r.json()["id"]
        # warehouse staff may look but not change suppliers
        self.assertEqual(self.post("/api/suppliers/", {"name": "X", "contact_email": "x@example.com",
                                                       "lead_time_days": 1, "trust_group": "LONG_CREDIT"}, self.s).status_code, 403)

        # add the product to the supplier, change its cost, then remove it
        self.assertEqual(self.post(f"/api/suppliers/{sid}/skus/", {"sku_code": sku.code, "unit_cost": "2.50"}, self.m).status_code, 201)
        self.assertEqual(self.post(f"/api/suppliers/{sid}/skus/", {"sku_code": sku.code, "unit_cost": "-1"}, self.m).status_code, 400)
        detail = self.client.get(f"/api/suppliers/{sid}/", **self.s).json()
        self.assertEqual([(x["sku_code"], x["product"]) for x in detail["skus"]], [(sku.code, sku.product.name)])
        self.assertEqual(self.client.delete(f"/api/suppliers/{sid}/skus/{sku.code}/", **self.s).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/suppliers/{sid}/skus/{sku.code}/", **self.m).status_code, 200)
        self.assertEqual(self.client.get(f"/api/suppliers/{sid}/", **self.m).json()["skus"], [])
        self.assertEqual(self.client.delete(f"/api/suppliers/{sid}/skus/{sku.code}/", **self.m).status_code, 404)

        # renaming onto another supplier's name is refused
        other = f.supplier("QuickChip")
        r = self.client.patch(f"/api/suppliers/{sid}/", {"name": "quickchip"}, content_type="application/json", **self.m)
        self.assertEqual((r.status_code, r.json()["field"]), (409, "name"))

        # deactivate and reactivate
        self.assertFalse(self.post(f"/api/suppliers/{sid}/deactivate/", {}, self.m).json()["is_active"])
        self.assertTrue(self.post(f"/api/suppliers/{sid}/reactivate/", {}, self.m).json()["is_active"])

        # a supplier with purchase orders is kept; one without can be deleted
        f.sent_po(other, sku.code, 5, self.manager)
        r = self.client.delete(f"/api/suppliers/{other.pk}/", **self.m)
        self.assertEqual(r.status_code, 409)
        self.assertIn("Deactivate it instead", r.json()["error"])
        self.assertEqual(self.client.delete(f"/api/suppliers/{sid}/", **self.m).status_code, 200)
        self.assertEqual(self.client.get(f"/api/suppliers/{sid}/", **self.m).status_code, 404)
