"""Service tests against the real database (MySQL in Docker)."""
from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from inventory import container
from inventory.enums import AdjustmentReason, MovementType, POStatus, StockStatus, TrustGroup
from inventory.errors import Conflict, DomainError
from inventory.models import PurchaseOrder, StockMovement

from . import factories as f


class ReservationTests(TestCase):
    def setUp(self):
        self.staff = f.staff()
        self.sku = f.batch_sku("RES-10K", reorder_point=5)
        po = f.sent_po(f.supplier(), "RES-10K", 20, self.staff)
        line = po.lines.first()
        today = timezone.localdate()
        receive = container.receiving().receive
        self.old = receive(po.pk, line.pk, 6, "A-01-01-A", self.staff, batch_no="OLD", received_on=today - timedelta(days=50))[0]
        self.new = receive(po.pk, line.pk, 14, "A-01-01-B", self.staff, batch_no="NEW", received_on=today - timedelta(days=5))[0]
        self.service = container.reservations()

    def test_reserve_takes_oldest_batch_first(self):
        result = self.service.reserve("ORD-1-1", "RES-10K", 8)
        self.assertTrue(result.ok)
        self.old.refresh_from_db()
        self.new.refresh_from_db()
        self.assertEqual((self.old.qty_reserved, self.new.qty_reserved), (6, 2))
        self.assertEqual(self.service.available("RES-10K"), 12)

    def test_allocations_list_units_by_location(self):
        self.service.reserve("ORD-1-1", "RES-10K", 8)
        allocations = self.service.allocations("ORD-1-1")
        self.assertEqual([(a.unit_ref, a.qty) for a in allocations], [(self.old.unit_ref, 6), (self.new.unit_ref, 2)])
        self.assertEqual(allocations[0].location_code, self.old.location_code)
        self.assertIsNone(allocations[0].serial_no)

    def test_shortfall_reserves_nothing(self):
        result = self.service.reserve("ORD-1-1", "RES-10K", 25)
        self.assertFalse(result.ok)
        self.assertEqual(result.shortfall, 5)
        self.assertEqual(self.service.available("RES-10K"), 20)

    def test_release_then_commit_rules(self):
        self.service.reserve("ORD-1-1", "RES-10K", 4)
        self.service.release("ORD-1-1")
        self.assertEqual(self.service.available("RES-10K"), 20)

        self.service.reserve("ORD-2-1", "RES-10K", 4)
        self.service.commit("ORD-2-1")
        self.old.refresh_from_db()
        self.assertEqual(self.old.qty_on_hand, 2)
        with self.assertRaises(Conflict):  # BR-06: no release after despatch
            self.service.release("ORD-2-1")

    def test_events_after_commit(self):
        listener = container.orders_listener()
        listener.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.service.reserve("ORD-1-1", "RES-10K", 20)
        events = [e["event"] for e in listener.recent()]
        self.assertIn("OUT_OF_STOCK", events)
        self.assertIn("LOW_STOCK", events)

    def test_quarantined_stock_cannot_be_reserved(self):
        container.stock().quarantine(self.old.unit_ref, "Water damage", self.staff)
        self.assertEqual(self.service.available("RES-10K"), 14)

    def test_every_change_is_logged_and_log_is_append_only(self):
        self.service.reserve("ORD-1-1", "RES-10K", 3)
        types = set(StockMovement.objects.values_list("type", flat=True))
        self.assertEqual(types, {MovementType.RECEIPT, MovementType.RESERVE})
        movement = StockMovement.objects.first()
        movement.qty_change = 999
        with self.assertRaises(DomainError):
            movement.save()
        with self.assertRaises(DomainError):
            StockMovement.objects.all().delete()

    def test_deactivate_sku_with_reservation_is_blocked(self):
        self.service.reserve("ORD-1-1", "RES-10K", 1)
        with self.assertRaises(Conflict):
            container.catalogue().deactivate_sku("RES-10K")


class SerialReturnTests(TestCase):
    def test_serial_return_restock(self):
        staff = f.staff()
        f.serial_sku("RPI5-4GB")
        po = f.sent_po(f.supplier(), "RPI5-4GB", 2, staff)
        units = container.receiving().receive(po.pk, po.lines.first().pk, 2, "D-01-01-A", staff, serials=["S-1", "S-2"])
        service = container.reservations()
        service.reserve("ORD-9-1", "RPI5-4GB", 1)
        service.commit("ORD-9-1")
        shipped = next(u for u in units if u.serial_no == "S-1")
        shipped.refresh_from_db()
        self.assertEqual(shipped.status, StockStatus.SHIPPED)
        service.restock(shipped.unit_ref, "D-01-02-A")
        self.assertEqual(service.available("RPI5-4GB"), 2)


class ReceivingTests(TestCase):
    def setUp(self):
        self.staff = f.staff()
        f.batch_sku("LCD-1602")
        self.po = f.sent_po(f.supplier(), "LCD-1602", 10, self.staff)
        self.line = self.po.lines.first()

    def test_partial_then_full_receipt_updates_po(self):
        receive = container.receiving().receive
        receive(self.po.pk, self.line.pk, 4, "C-01-01-A", self.staff, batch_no="L1")
        self.po.refresh_from_db()
        self.assertEqual(self.po.status, POStatus.PARTIALLY_RECEIVED)
        receive(self.po.pk, self.line.pk, 6, "C-01-01-A", self.staff, batch_no="L2")
        self.po.refresh_from_db()
        self.assertEqual(self.po.status, POStatus.RECEIVED)
        self.assertIsNotNone(self.po.received_at)

    def test_over_receipt_needs_override(self):
        receive = container.receiving().receive
        with self.assertRaises(Conflict):
            receive(self.po.pk, self.line.pk, 11, "C-01-01-A", self.staff, batch_no="L1")
        receive(self.po.pk, self.line.pk, 11, "C-01-01-A", self.staff, batch_no="L1", allow_over=True)

    def test_bad_location_rejected(self):
        receive = container.receiving().receive
        with self.assertRaises(DomainError):
            receive(self.po.pk, self.line.pk, 1, "shelf 4", self.staff, batch_no="L1")

    @override_settings(INVENTORY_WAREHOUSE_LOCATION="WH-01-01-A")
    def test_quantity_only_goes_into_the_warehouse(self):
        receive = container.receiving().receive
        first = receive(self.po.pk, self.line.pk, 3, None, self.staff)[0]
        self.assertEqual(first.location_code, "WH-01-01-A")
        self.assertEqual(first.batch_no, f"PO{self.po.pk}-{timezone.localdate():%Y%m%d}")
        # every later delivery goes to the same place
        self.assertEqual(receive(self.po.pk, self.line.pk, 2, None, self.staff)[0].location_code, "WH-01-01-A")

    def test_serial_items_get_warehouse_unit_numbers(self):
        f.serial_sku("RPI5-8GB")
        po = f.sent_po(f.supplier("PiParts"), "RPI5-8GB", 5, self.staff)
        line = po.lines.first()
        receive = container.receiving().receive
        units = receive(po.pk, line.pk, 2, None, self.staff)
        self.assertEqual([u.serial_no for u in units], [f"RPI5-8GB-PO{po.pk}-{line.pk}-0001", f"RPI5-8GB-PO{po.pk}-{line.pk}-0002"])
        units = receive(po.pk, line.pk, 3, None, self.staff)  # numbering carries on, so no clashes
        self.assertEqual(units[0].serial_no, f"RPI5-8GB-PO{po.pk}-{line.pk}-0003")
        self.assertEqual(len({u.location_code for u in units}), 1)


class PurchaseOrderTests(TestCase):
    def test_untested_supplier_needs_approval(self):
        staff, manager = f.staff(), f.manager()
        f.batch_sku("USBC-2M")
        horizon = f.supplier("Horizon", TrustGroup.NEW_UNTESTED, 7)
        container.suppliers().link_sku(horizon.pk, "USBC-2M", "2.10")
        po = container.restock().create_po(horizon.pk, [{"sku_code": "USBC-2M", "qty": 50}], staff)
        with self.assertRaises(Conflict):
            container.restock().send_po(po.pk)
        container.restock().approve_po(po.pk, manager)
        self.assertEqual(container.restock().send_po(po.pk).status, POStatus.SENT)

    def test_suggest_po_picks_preferred_then_trust(self):
        f.batch_sku("RES-1K", reorder_point=100)
        quick = f.supplier("Quick", TrustGroup.QUICK_TURNAROUND, 3)
        slow = f.supplier("Slow", TrustGroup.LONG_CREDIT, 20)
        container.suppliers().link_sku(quick.pk, "RES-1K", "0.01")
        container.suppliers().link_sku(slow.pk, "RES-1K", "0.01")
        self.assertEqual(container.restock().suggest_po("RES-1K").supplier_id, quick.pk)
        PurchaseOrder.objects.all().delete()
        container.suppliers().set_preferred(slow.pk, "RES-1K")
        self.assertEqual(container.restock().suggest_po("RES-1K").supplier_id, slow.pk)
        with self.assertRaises(Conflict):  # already on order
            container.restock().suggest_po("RES-1K")


class CycleCountTests(TestCase):
    def test_variance_posted_only_after_approval(self):
        staff, manager = f.staff(), f.manager()
        f.batch_sku("RES-10K")
        po = f.sent_po(f.supplier(), "RES-10K", 100, staff)
        unit = f.receive_batch(po, 100, "A-01-01-A", staff, "B1")
        service = container.adjustments()
        count = service.start_count("A-01-01-A", staff)
        self.assertEqual(count.lines.get().system_qty, 100)
        service.record(count.pk, "RES-10K", 97)
        service.submit_count(count.pk)
        unit.refresh_from_db()
        self.assertEqual(unit.qty_on_hand, 100)  # nothing posted yet
        service.approve_count(count.pk, manager)
        unit.refresh_from_db()
        self.assertEqual(unit.qty_on_hand, 97)
        adj = StockMovement.objects.get(type=MovementType.ADJUSTMENT)
        self.assertEqual((adj.qty_change, adj.reason, adj.user), (-3, AdjustmentReason.COUNT_VARIANCE, manager))

    def test_manual_adjustment_needs_valid_reason(self):
        staff = f.staff()
        f.batch_sku("RES-10K")
        po = f.sent_po(f.supplier(), "RES-10K", 10, staff)
        unit = f.receive_batch(po, 10, "A-01-01-A", staff, "B1")
        with self.assertRaises(DomainError):
            container.adjustments().adjust(unit.unit_ref, -1, "COUNT_VARIANCE", staff)
        container.adjustments().adjust(unit.unit_ref, -2, AdjustmentReason.DAMAGED, staff)
        unit.refresh_from_db()
        self.assertEqual(unit.qty_on_hand, 8)


class ReportTests(TestCase):
    def test_ageing_and_lead_times(self):
        staff = f.staff()
        f.batch_sku("RES-10K")
        po = f.sent_po(f.supplier(lead=3), "RES-10K", 10, staff)
        f.receive_batch(po, 10, "A-01-01-A", staff, "B1", days_ago=120)
        PurchaseOrder.objects.filter(pk=po.pk).update(
            sent_at=timezone.now() - timedelta(days=10), received_at=timezone.now() - timedelta(days=2)
        )
        reports = container.reports()
        self.assertEqual(reports.ageing()[0].band, "91-180")
        row = reports.lead_times()[0]
        self.assertEqual((row.promised_days, row.actual_days, row.late_by_days), (3, 8, 5))
        self.assertEqual([r.sku_code for r in reports.slow_moving(90)], ["RES-10K"])
        self.assertIn("sku_code", reports.export_csv("ageing").splitlines()[0])
