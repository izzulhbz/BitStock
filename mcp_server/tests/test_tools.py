"""The MCP server as an AI client sees it: every call goes through a real client, connected in memory."""
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from asgiref.sync import async_to_sync
from django.contrib.auth.models import Group
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.utils import timezone
from mcp import Client

from common.roles import WAREHOUSE_STAFF
from inventory.enums import POStatus, TrustGroup
from inventory.models import PurchaseOrder
from inventory.tests import factories as inv
from mcp_server.container import build_server
from orders.models import Order
from orders.tests import factories as f

ORDER_TOOLS = {"list_orders", "get_order_progress"}
READ_INVENTORY = {"search_catalogue", "get_stock", "list_low_stock", "get_supplier_options", "list_purchase_orders"}


class McpTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # As Django's own test client does: closing the connection would end the test's transaction.
        cls.enterClassContext(patch("mcp_server.registry.close_old_connections"))

    def tools(self, user) -> dict:
        server = build_server(user.username)

        async def ask():
            async with Client(server) as client:
                return (await client.list_tools()).tools

        return {t.name: t for t in async_to_sync(ask)()}

    def call(self, user, name: str, server=None, **arguments):
        server = server or build_server(user.username)

        async def ask():
            async with Client(server) as client:
                return await client.call_tool(name, arguments)

        return async_to_sync(ask)()

    def ok(self, user, name: str, **arguments):
        """The tool's result. Lists arrive wrapped as {"result": [...]}, since MCP results are objects."""
        result = self.call(user, name, **arguments)
        self.assertFalse(result.is_error, result.content)
        data = result.structured_content
        return data["result"] if set(data) == {"result"} else data

    def refused(self, user, name: str, server=None, **arguments) -> str:
        result = self.call(user, name, server=server, **arguments)
        self.assertTrue(result.is_error, result.structured_content)
        return result.content[0].text


class AccessTests(McpTestCase):
    def test_each_role_is_offered_only_its_tools(self):
        cases = [
            (inv.manager(), READ_INVENTORY | ORDER_TOOLS | {"draft_purchase_order"}),
            (f.warehouse(), READ_INVENTORY | ORDER_TOOLS | {"draft_purchase_order"}),
            (f.sales(), ORDER_TOOLS | {"search_catalogue"}),
            (f.ops(), ORDER_TOOLS | {"search_catalogue", "list_late_orders"}),
            (f.customer().user, set()),
        ]
        for user, expected in cases:
            with self.subTest(user=user.username):
                self.assertEqual(set(self.tools(user)), expected)

    def test_drafting_is_the_only_tool_that_writes(self):
        tools = self.tools(f.warehouse())
        self.assertEqual({n for n, t in tools.items() if not t.annotations.read_only_hint}, {"draft_purchase_order"})
        self.assertTrue(all(t.description and t.output_schema for t in tools.values()))

    def test_losing_a_role_or_the_account_stops_a_running_server(self):
        user = f.warehouse()
        server = build_server(user.username)
        self.assertFalse(self.call(user, "list_low_stock", server=server).is_error)

        user.groups.remove(Group.objects.get(name=WAREHOUSE_STAFF))
        self.assertIn("needs the role", self.refused(user, "list_low_stock", server=server))

        user.is_active = False
        user.save()
        self.assertIn("not an active BitStock user", self.refused(user, "list_low_stock", server=server))

    def test_the_command_refuses_customers_and_unknown_users(self):
        for username in (f.customer().user.username, "nobody"):
            with self.subTest(username=username), self.assertRaises(CommandError):
                call_command("run_mcp_server", user=username, stdout=StringIO())


class CatalogueToolTests(McpTestCase):
    def setUp(self):
        self.user = f.warehouse()
        f.sku("CABLE-1M", "9.90")
        f.sku("CABLE-2M", "12.90")
        f.receive("CABLE-1M", 7)

    def test_search_gives_price_and_availability_and_says_when_it_is_cut_short(self):
        page = self.ok(self.user, "search_catalogue", text="cable")
        self.assertEqual([(i["sku_code"], i["unit_price"], i["available"]) for i in page["items"]],
                         [("CABLE-1M", "9.90", 7), ("CABLE-2M", "12.90", 0)])
        page = self.ok(self.user, "search_catalogue", limit=1)
        self.assertEqual((page["total_matches"], len(page["items"])), (2, 1))

    def test_stock_counts_what_orders_have_reserved(self):
        f.place(f.customer(), [("CABLE-1M", 2)])
        level = self.ok(self.user, "get_stock", sku_code="CABLE-1M")
        self.assertEqual((level["on_hand"], level["reserved"], level["available"]), (7, 2, 5))

    def test_an_unknown_sku_is_explained_to_the_model(self):
        self.assertIn("NOPE", self.refused(self.user, "get_stock", sku_code="NOPE"))


class RestockToolTests(McpTestCase):
    def setUp(self):
        self.user = f.warehouse()
        inv.batch_sku("RES-10K", reorder_point=10)
        self.fast = inv.supplier("Fast", lead=2)
        self.new = inv.supplier("Newcomer", trust=TrustGroup.NEW_UNTESTED, lead=1)
        for supplier in (self.fast, self.new):
            inv.container.suppliers().link_sku(supplier.pk, "RES-10K", "1.00")

    def draft(self, supplier, qty=100, sku_code="RES-10K") -> dict:
        return {"supplier_id": supplier.pk, "lines": [{"sku_code": sku_code, "qty": qty}]}

    def test_from_low_stock_to_a_draft(self):
        [item] = self.ok(self.user, "list_low_stock")
        self.assertEqual((item["sku_code"], item["available"], item["on_order"]), ("RES-10K", 0, 0))

        options = self.ok(self.user, "get_supplier_options", sku_code="RES-10K")
        self.assertEqual([(o["supplier"], o["recommended"]) for o in options], [("Newcomer", False), ("Fast", True)])

        po = self.ok(self.user, "draft_purchase_order", **self.draft(self.fast))
        self.assertEqual((po["status"], po["needs_manager_approval"]), ("DRAFT", False))
        self.assertEqual(PurchaseOrder.objects.get(pk=po["purchase_order_id"]).created_by, self.user)
        self.assertEqual(self.ok(self.user, "list_low_stock")[0]["on_order"], 100)

    def test_a_draft_to_an_untested_supplier_says_a_manager_must_approve(self):
        self.assertTrue(self.ok(self.user, "draft_purchase_order", **self.draft(self.new))["needs_manager_approval"])

    def test_business_rules_and_bad_input_create_nothing(self):
        inv.batch_sku("OTHER")
        self.assertIn("does not supply OTHER",
                      self.refused(self.user, "draft_purchase_order", **self.draft(self.fast, sku_code="OTHER")))
        self.refused(self.user, "draft_purchase_order", **self.draft(self.fast, qty=0))
        self.refused(self.user, "draft_purchase_order", supplier_id=self.fast.pk, lines=[])
        self.assertFalse(PurchaseOrder.objects.exists())

    def test_purchase_orders_filter_by_status(self):
        self.ok(self.user, "draft_purchase_order", **self.draft(self.fast))
        self.assertEqual(len(self.ok(self.user, "list_purchase_orders", status=POStatus.DRAFT.value)), 1)
        self.assertEqual(self.ok(self.user, "list_purchase_orders", status=POStatus.SENT.value), [])
        self.refused(self.user, "list_purchase_orders", status="LOST")


class OrderToolTests(McpTestCase):
    def setUp(self):
        self.ops = f.ops()
        f.sku("MOUSE", "50.00")
        f.receive("MOUSE", 5)
        self.order = f.place(f.customer("Alice"), [("MOUSE", 1)])

    def test_progress_leaves_out_the_customers_details(self):
        result = self.call(self.ops, "get_order_progress", order_no=self.order.order_no)
        progress = result.structured_content
        self.assertEqual((progress["status"], progress["is_late"]), ("PAID", False))
        self.assertEqual([(line["sku_code"], line["qty"]) for line in progress["lines"]], [("MOUSE", 1)])
        sent = result.model_dump_json()
        for private in (self.order.customer.name, self.order.customer.email, f.ADDRESS["line1"]):
            self.assertNotIn(private, sent)

    def test_orders_filter_by_status_and_leave_out_the_customer(self):
        page = self.ok(self.ops, "list_orders", status="PAID")
        self.assertEqual([(o["order_no"], o["units"]) for o in page["orders"]], [(self.order.order_no, 1)])
        self.assertNotIn("customer", str(page))
        self.assertEqual(self.ok(self.ops, "list_orders", status="PACKED"), {"total_matches": 0, "orders": []})

    def test_late_orders(self):
        self.assertEqual(self.ok(self.ops, "list_late_orders"), [])
        Order.objects.filter(pk=self.order.pk).update(paid_at=timezone.now() - timedelta(days=30))
        [late] = self.ok(self.ops, "list_late_orders")
        self.assertEqual(late["order_no"], self.order.order_no)
        self.assertGreater(late["days_late"], 0)
