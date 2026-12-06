"""Service-level tests: the whole order flow through both modules, with fake gateways."""
import io
import os
from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from contracts import CatalogueQuery
from common.errors import Conflict, DomainError, NotFound, PaymentFailed, UpstreamError
from inventory import container as inventory
from inventory.models import Reservation
from orders import container
from orders.dtos import TrackingUpdate
from orders.enums import LineStatus, NotificationOutcome, OrderStatus, ParcelStatus, RefundStatus, ReturnStage
from orders.models import NotificationRecord, Order, Refund

from . import factories as f


class FlowTestCase(TestCase):
    """Two SKUs in stock: a serialised Pi (S$100) and a batch resistor (S$0.50)."""

    def setUp(self):
        self.staff = f.warehouse()
        f.sku("PI", "100.00", weight_g=50, serial=True)
        f.receive("PI", 3, "D-01-01-A", serials=["PI-1", "PI-2", "PI-3"])
        f.sku("RES", "0.50", weight_g=1)
        f.receive("RES", 100, "A-01-01-A")
        self.alice = f.customer("Alice")
        container.payments().refunds_down = False
        for courier in container.couriers():
            courier.down = False

    def ship(self, order, status="DELIVERED"):
        order = f.reload(order)
        pick_list = container.fulfilment().create_pick_list([order.order_no], self.staff)
        for pick in pick_list.in_walk_order():
            container.fulfilment().confirm_pick(pick.pk, pick.qty_to_pick, pick.serial_no, self.staff)
        parcel = container.fulfilment().pack(order.order_no, [line.line_no for line in order.lines.all()], 500, "S", self.staff)
        parcel = container.shipping().book(parcel.pk, None, self.staff)
        container.shipping().mark_collected(parcel.pk, self.staff)
        if status:
            container.shipping().apply_tracking(TrackingUpdate(parcel.tracking_no, status, timezone.now()))
        return f.reload(order)


class CheckoutTests(FlowTestCase):
    def test_quote_shows_supply_charges_and_gst(self):
        container.checkout().add_to_basket(self.alice, "PI", 5)
        container.checkout().add_to_basket(self.alice, "RES", 10)
        quote = container.checkout().quote(self.alice, "NEXT_DAY")
        self.assertEqual([line.supply for line in quote.lines], ["PART", "FULL"])  # FR-OP-03
        self.assertEqual(quote.weight_g, 260)
        self.assertEqual(quote.delivery_charge, Decimal("8.00"))
        self.assertEqual(quote.subtotal, Decimal("505.00"))
        self.assertEqual(quote.gst, Decimal("46.17"))  # 9% of 513.00
        self.assertEqual(quote.total, Decimal("559.17"))

    def test_place_order_reserves_and_pays(self):
        order = f.place(self.alice, [("PI", 2), ("RES", 10)], "NEXT_DAY")
        self.assertEqual(order.status, OrderStatus.PAID)
        self.assertEqual(order.payment.amount, order.total())
        self.assertEqual(inventory.reservations().available("PI"), 1)
        self.assertEqual(len(container.basket_repo.basket_for(self.alice).lines.all()), 0)
        self.assertEqual([line.ref() for line in order.lines.all()], [f"ORD-{order.order_no}-1", f"ORD-{order.order_no}-2"])

    def test_shortfall_reserves_nothing(self):  # FR-OP-06, NFR-SA-01
        with self.assertRaises(Conflict) as ctx:
            f.place(self.alice, [("RES", 10), ("PI", 4)])
        self.assertEqual(ctx.exception.details["shortfalls"], [{"sku_code": "PI", "requested": 4, "shortfall": 1}])
        self.assertEqual(inventory.reservations().available("RES"), 100)
        self.assertFalse(Order.objects.exists())

    def test_declined_payment_releases_everything(self):  # FR-OP-07
        with self.assertRaises(PaymentFailed):
            f.place(self.alice, [("PI", 1)], token="tok_decline")
        self.assertEqual(inventory.reservations().available("PI"), 3)
        order = Order.objects.get()
        self.assertEqual(order.status, OrderStatus.CANCELLED)
        self.assertIn("payment failed", order.history.last().note)

    def test_price_is_kept_on_the_line(self):  # FR-OP-09
        order = f.place(self.alice, [("RES", 10)])
        inventory.catalogue().update_sku("RES", {"unit_price": "0.90"})
        self.assertEqual(f.reload(order).lines.first().unit_price, Decimal("0.50"))

    def test_closed_customer_cannot_order(self):  # FR-CU-06
        container.customers().close(self.alice)
        with self.assertRaises(Conflict):
            f.place(self.alice, [("RES", 1)])

    def test_in_store_collect_now(self):  # FR-OP-10
        seller = f.sales()
        walk_in = container.customers().create_walk_in("Walk In", None, "+65 8000 0000", seller)
        order = container.checkout().place_in_store(walk_in, seller, [("PI", 1)], True, None, None, "tok_visa")
        self.assertEqual((order.channel, order.status, order.placed_by), ("IN_STORE", OrderStatus.DELIVERED, seller))
        self.assertEqual(order.delivery_charge, Decimal("0.00"))
        self.assertEqual(inventory.reservations().available("PI"), 2)
        self.assertEqual(order.lines.first().status, LineStatus.DELIVERED)

    def test_walk_in_needs_email_or_phone(self):  # FR-CU-03
        with self.assertRaises(DomainError):
            container.customers().create_walk_in("No Contact", None, None, f.sales())

    def test_duplicate_email_rejected(self):  # FR-CU-02
        with self.assertRaises(Conflict):
            container.customers().register("Copy", self.alice.email, "1", f.PASSWORD, f.ADDRESS)


class BackOrderTests(FlowTestCase):
    def test_back_order_is_reserved_when_stock_returns(self):  # FR-OP-12, FR-NT-06
        first = f.place(self.alice, [("PI", 3)])
        bob = f.customer("Bob")
        second = f.place(bob, [("PI", 1)], back_order=True)
        self.assertEqual(second.lines.first().status, LineStatus.BACK_ORDERED)
        with self.captureOnCommitCallbacks(execute=True):
            container.orders().cancel_line(first.order_no, 1, self.alice.user)
        self.assertEqual(f.reload(second).lines.first().status, LineStatus.RESERVED)
        self.assertTrue(NotificationRecord.objects.filter(customer=bob, event="BACK_ORDER_RESERVED").exists())


class CancelTests(FlowTestCase):
    def test_cancel_line_releases_and_refunds(self):  # FR-TR-04
        order = f.place(self.alice, [("PI", 1), ("RES", 10)], "NEXT_DAY")
        container.orders().cancel_line(order.order_no, 1, self.alice.user)
        order = f.reload(order)
        self.assertEqual(inventory.reservations().available("PI"), 3)
        self.assertEqual(order.payment.committed_refunds(), Decimal("109.00"))
        self.assertEqual(order.status, OrderStatus.PAID)

    def test_cancel_whole_order_refunds_everything(self):
        order = f.place(self.alice, [("PI", 1), ("RES", 10)], "NEXT_DAY")
        container.orders().cancel(order.order_no, self.alice.user)
        order = f.reload(order)
        self.assertEqual(order.status, OrderStatus.CANCELLED)
        self.assertEqual(order.payment.refundable(), Decimal("0.00"))

    def test_picked_line_needs_put_back(self):  # FR-TR-06
        order = f.place(self.alice, [("PI", 1)])
        pick_list = container.fulfilment().create_pick_list([order.order_no], self.staff)
        pick = pick_list.in_walk_order()[0]
        container.fulfilment().confirm_pick(pick.pk, 1, pick.serial_no, self.staff)
        _, put_back = container.orders().cancel(order.order_no, self.staff)
        self.assertEqual(put_back[0]["serial_no"], pick.serial_no)
        self.assertEqual(len(container.fulfilment().put_backs()), 1)

    def test_customer_cannot_see_or_cancel_others_orders(self):  # NFR-SE-01
        order = f.place(self.alice, [("RES", 1)])
        bob = f.customer("Bob")
        with self.assertRaises(NotFound):
            container.orders().get(order.order_no, bob.user)
        with self.assertRaises(NotFound):
            container.orders().cancel(order.order_no, bob.user)

    def test_despatched_line_cannot_be_cancelled(self):  # FR-TR-05
        order = self.ship(f.place(self.alice, [("RES", 5)]), status=None)
        with self.assertRaises(Conflict):
            container.orders().cancel(order.order_no, self.alice.user)


class FulfilmentTests(FlowTestCase):
    def test_pick_queue_puts_next_day_first(self):  # FR-FL-01
        slow = f.place(self.alice, [("RES", 1)], "ONE_WEEK")
        fast = f.place(self.alice, [("RES", 1)], "NEXT_DAY")
        self.assertEqual([o.order_no for o in container.fulfilment().pick_queue()], [fast.order_no, slow.order_no])

    def test_pick_list_uses_allocations_in_location_order(self):  # FR-FL-02
        order = f.place(self.alice, [("PI", 1), ("RES", 4)])
        pick_list = container.fulfilment().create_pick_list([order.order_no], self.staff)
        self.assertEqual([p.location_code for p in pick_list.in_walk_order()], ["A-01-01-A", "D-01-01-A"])
        self.assertEqual(f.reload(order).status, OrderStatus.PICKING)
        with self.assertRaises(Conflict):  # nothing left to pick
            container.fulfilment().create_pick_list([order.order_no], self.staff)

    def test_wrong_serial_is_refused(self):  # FR-FL-04
        order = f.place(self.alice, [("PI", 1)])
        pick = container.fulfilment().create_pick_list([order.order_no], self.staff).in_walk_order()[0]
        other = next(s for s in ["PI-1", "PI-2", "PI-3"] if s != pick.serial_no)
        with self.assertRaises(Conflict):
            container.fulfilment().confirm_pick(pick.pk, 1, other, self.staff)
        container.fulfilment().confirm_pick(pick.pk, 1, pick.serial_no, self.staff)

    def test_short_pick_makes_line_unobtainable_and_refunds(self):  # FR-FL-05
        order = f.place(self.alice, [("PI", 1), ("RES", 2)])
        picks = container.fulfilment().create_pick_list([order.order_no], self.staff).in_walk_order()
        pi_pick = next(p for p in picks if p.serial_no)
        result = container.fulfilment().report_short(pi_pick.pk, "Unit missing from bin", self.staff)
        self.assertEqual(result["line_status"], LineStatus.UNOBTAINABLE)
        order = f.reload(order)
        self.assertEqual(order.payment.committed_refunds(), Decimal("109.00"))
        self.assertEqual(inventory.reservations().available("PI"), 3)

    def test_pack_shows_handling_labels(self):  # FR-FL-07
        f.sku("LIPO", "9.80", weight_g=40, category="BATTERY")
        f.receive("LIPO", 5, "E-01-01-A")
        order = f.place(self.alice, [("LIPO", 1)])
        pick = container.fulfilment().create_pick_list([order.order_no], self.staff).in_walk_order()[0]
        container.fulfilment().confirm_pick(pick.pk, 1, None, self.staff)
        parcel = container.fulfilment().pack(order.order_no, [1], 120, "S", self.staff)
        self.assertEqual(parcel.handling_labels(), ["Lithium battery (UN3481)"])
        self.assertEqual(f.reload(order).status, OrderStatus.PACKED)  # FR-FL-08


class ShippingTests(FlowTestCase):
    def packed_parcel(self, items, method):
        order = f.place(self.alice, items, method)
        for pick in container.fulfilment().create_pick_list([order.order_no], self.staff).in_walk_order():
            container.fulfilment().confirm_pick(pick.pk, pick.qty_to_pick, pick.serial_no, self.staff)
        return container.fulfilment().pack(order.order_no, [line.line_no for line in order.lines.all()], 900, "M", self.staff)

    def test_cheapest_qualifying_courier_is_default(self):  # FR-SH-01
        options = container.shipping().suggest_couriers(self.packed_parcel([("RES", 1)], "THREE_DAY").pk)
        self.assertEqual([(o.code, o.is_default) for o in options], [("PFW", True), ("VAN", False), ("DHL", False)])

    def test_battery_parcel_skips_air_courier(self):
        f.sku("LIPO", "9.80", weight_g=40, category="BATTERY")
        f.receive("LIPO", 5, "E-01-01-A")
        options = container.shipping().suggest_couriers(self.packed_parcel([("LIPO", 1)], "NEXT_DAY").pk)
        self.assertEqual([o.code for o in options], ["VAN"])

    def test_failed_booking_keeps_parcel_packed(self):  # FR-SH-03
        parcel = self.packed_parcel([("RES", 1)], "THREE_DAY")
        container.shipping().set_outage("PFW", True)
        with self.assertRaises(UpstreamError):
            container.shipping().book(parcel.pk, None, self.staff)
        parcel = container.shipping().get_parcel(parcel.pk)
        self.assertEqual(parcel.status, ParcelStatus.PACKED)
        self.assertIn("PFW", parcel.booking_error)
        parcel = container.shipping().book(parcel.pk, "VAN", self.staff)
        self.assertEqual((parcel.status, parcel.courier_code), (ParcelStatus.BOOKED, "VAN"))

    def test_collect_commits_stock_and_tracking_delivers(self):  # FR-SH-04..06
        order = self.ship(f.place(self.alice, [("PI", 1)], "NEXT_DAY"), status=None)
        self.assertEqual(order.status, OrderStatus.DESPATCHED)
        self.assertEqual(Reservation.objects.get(order_line_ref=order.lines.first().ref()).status, "COMMITTED")
        parcel = order.parcels.first()
        container.shipping().apply_tracking(TrackingUpdate(parcel.tracking_no, "DELIVERED", timezone.now()))
        order = f.reload(order)
        self.assertEqual(order.status, OrderStatus.DELIVERED)
        self.assertIsNotNone(order.lines.first().delivered_at)

    def test_late_orders_flagged_once(self):  # FR-SH-07
        order = f.place(self.alice, [("RES", 1)], "NEXT_DAY")
        later = timezone.localdate() + timedelta(days=10)
        self.assertEqual([o.order_no for o in container.shipping().flag_late(later)], [order.order_no])
        self.assertEqual(container.shipping().flag_late(later), [])


class ReturnTests(FlowTestCase):
    def delivered(self, items, method="NEXT_DAY"):
        return self.ship(f.place(self.alice, items, method))

    def test_full_five_stage_flow(self):  # FR-RR-01..09
        order = self.delivered([("PI", 1)])
        serial = order.lines.first().pick_lines.first().serial_no
        ret = container.returns().request(self.alice, order.order_no, [{"line_no": 1, "qty": 1, "reason": "FAULTY"}])
        rl = ret.lines.first()
        returns = container.returns()
        with self.assertRaises(Conflict):  # FR-RR-10: cannot skip Received
            returns.inspect(rl.pk, "RESELLABLE", "", self.staff)
        with self.assertRaises(Conflict):  # serial must be one that was sold on the line
            returns.receive(rl.pk, "NOT-OURS", self.staff)
        returns.receive(rl.pk, serial, self.staff)
        returns.inspect(rl.pk, "NEEDS_REPACKAGING", "Box crushed", self.staff)
        refund = returns.refund(rl.pk, self.staff)
        self.assertEqual(refund.status, RefundStatus.ISSUED)
        self.assertEqual(refund.amount, Decimal("117.72"))  # 109.00 + delivery share 8.72 (faulty: BR-07)
        returns.repackage(rl.pk, self.staff)
        rl = returns.restock(rl.pk, "D-02-01-A", self.staff)
        self.assertEqual(rl.stage, ReturnStage.CLOSED)
        self.assertEqual(inventory.reservations().available("PI"), 3)
        self.assertEqual(rl.history.count(), 7)

    def test_changed_mind_does_not_refund_delivery(self):
        order = self.delivered([("PI", 1)])
        serial = order.lines.first().pick_lines.first().serial_no
        rl = container.returns().request(self.alice, order.order_no, [{"line_no": 1, "reason": "CHANGED_MIND"}]).lines.first()
        container.returns().receive(rl.pk, serial, self.staff)
        container.returns().inspect(rl.pk, "RESELLABLE", "", self.staff)
        self.assertEqual(container.returns().refund(rl.pk, self.staff).amount, Decimal("109.00"))

    def test_large_refund_needs_approval(self):  # FR-RR-07
        container.refunds().approval_limit = Decimal("100")
        try:
            order = self.delivered([("PI", 1)])
            serial = order.lines.first().pick_lines.first().serial_no
            rl = container.returns().request(self.alice, order.order_no, [{"line_no": 1, "reason": "FAULTY"}]).lines.first()
            container.returns().receive(rl.pk, serial, self.staff)
            container.returns().inspect(rl.pk, "RESELLABLE", "", self.staff)
            refund = container.returns().refund(rl.pk, self.staff)
            self.assertEqual(refund.status, RefundStatus.PENDING_APPROVAL)
            with self.assertRaises(Conflict):  # cannot repackage before the refund stage is done
                container.returns().repackage(rl.pk, self.staff)
            refund = container.returns().approve_refund(refund.pk, f.ops())
            self.assertEqual(refund.status, RefundStatus.ISSUED)
            self.assertEqual(container.return_repo.get_line(rl.pk).stage, ReturnStage.REFUND)
        finally:
            container.refunds().approval_limit = Decimal("500")

    def test_unfit_discard_writes_off_and_closes(self):  # FR-RR-05
        order = self.delivered([("RES", 10)])
        rl = container.returns().request(self.alice, order.order_no, [{"line_no": 1, "qty": 4, "reason": "DAMAGED_IN_TRANSIT"}]).lines.first()
        container.returns().receive(rl.pk, None, self.staff)
        container.returns().inspect(rl.pk, "UNFIT", "Legs bent", self.staff)
        rl = container.returns().decide_unfit(rl.pk, "PARTIAL", "1.00", "DISCARD", self.staff)
        self.assertEqual(rl.stage, ReturnStage.CLOSED)
        self.assertEqual(rl.refund.amount, Decimal("1.00"))

    def test_refund_retry_after_gateway_outage(self):
        order = self.delivered([("RES", 10)])
        rl = container.returns().request(self.alice, order.order_no, [{"line_no": 1, "qty": 2, "reason": "WRONG_ITEM"}]).lines.first()
        container.returns().receive(rl.pk, None, self.staff)
        container.returns().inspect(rl.pk, "RESELLABLE", "", self.staff)
        container.payments().refunds_down = True
        refund = container.returns().refund(rl.pk, self.staff)
        self.assertEqual(refund.status, RefundStatus.FAILED)
        container.payments().refunds_down = False
        self.assertEqual(container.returns().retry_refund(refund.pk, self.staff).status, RefundStatus.ISSUED)

    def test_cannot_return_more_than_bought_or_undelivered(self):
        order = self.delivered([("RES", 2)])
        with self.assertRaises(Conflict):
            container.returns().request(self.alice, order.order_no, [{"line_no": 1, "qty": 3, "reason": "FAULTY"}])
        pending = f.place(self.alice, [("RES", 1)])
        with self.assertRaises(Conflict):
            container.returns().request(self.alice, pending.order_no, [{"line_no": 1, "reason": "FAULTY"}])

    def test_refunds_never_exceed_payment(self):  # NFR-SA-04
        order = self.delivered([("RES", 10)])
        line = order.lines.first()
        refund = container.refunds().create(line, Decimal("999.00"), "test")
        self.assertEqual(refund.amount, line.paid_amount() + line.delivery_share())
        with self.assertRaises(DomainError):
            container.refunds().create(line, Decimal("1.00"), "again")
        self.assertEqual(Refund.objects.filter(order_line=line).count(), 1)


class NotificationTests(FlowTestCase):
    def test_receipt_always_by_email(self):  # FR-NT-04
        container.customers().set_preferences(self.alice, channels=[], events=[])
        with self.captureOnCommitCallbacks(execute=True):
            f.place(self.alice, [("RES", 1)])
        record = NotificationRecord.objects.get(customer=self.alice)
        self.assertEqual((record.event, record.channel, record.outcome), ("CONFIRMED", "EMAIL", NotificationOutcome.SENT))

    def test_daily_digest_and_retries(self):  # FR-NT-03, FR-NT-05
        container.customers().set_preferences(self.alice, channels=["EMAIL", "SMS"], frequency="DAILY_DIGEST")
        with self.captureOnCommitCallbacks(execute=True):
            order = f.place(self.alice, [("RES", 1), ("PI", 1)])
            container.orders().cancel_line(order.order_no, 1, self.alice.user)
        queued = NotificationRecord.objects.filter(outcome=NotificationOutcome.QUEUED)
        self.assertEqual(sorted(queued.values_list("channel", flat=True)), ["EMAIL", "SMS"])
        sms = next(n for n in container.notifiers() if n.channel == "SMS")
        sms.fail_next = 3
        self.assertEqual(container.notifications().send_digests(), 1)  # email went; SMS failed 3 times
        failed = NotificationRecord.objects.get(channel="SMS", digest_of__gt=0)
        self.assertEqual((failed.outcome, failed.attempts), (NotificationOutcome.FAILED, 3))


class ReportTests(FlowTestCase):
    def test_dashboard_and_reports(self):
        order = f.place(self.alice, [("PI", 1)], "NEXT_DAY")
        self.ship(order)
        f.place(self.alice, [("RES", 3)])
        reports = container.reports()
        dash = reports.dashboard()
        self.assertEqual(dash["orders_today"], 2)
        self.assertEqual(dash["waiting"]["to_pick"], 1)
        rows = reports.report("courier_performance")
        self.assertEqual(rows[0]["shipped"], 1)
        self.assertIn("courier,shipped", reports.export_csv("courier_performance"))
        self.assertIn("section,key,value", reports.export_csv("returns_summary"))


class SeedTests(TestCase):
    def test_seed_demo_loads_both_modules(self):
        os.environ.setdefault("DEMO_PASSWORD", "bright-demo-2026")
        call_command("seed_demo", stdout=io.StringIO())
        self.assertEqual(Order.objects.filter(status=OrderStatus.DELIVERED).count(), 2)
        self.assertEqual(len(container.fulfilment().pick_queue()), 2)
        self.assertTrue(Order.objects.filter(lines__status=LineStatus.BACK_ORDERED).exists())

        catalogue = inventory.catalogue()  # computer parts, with types, brands and specs to filter on
        self.assertEqual([t.slug for t in catalogue.product_types() if t.parent_slug is None],
                         ["components", "peripherals", "accessories"])
        codes = lambda **q: [s.code for s in catalogue.search(CatalogueQuery(**q))]  # noqa: E731
        self.assertEqual(codes(type_slug="graphics-cards", specs={"vram_gb": ["8"]}), ["GPU-4060TI-8G", "GPU-RX7600-8G"])
        self.assertEqual(codes(brand="corsair"), ["PSU-RM850X", "RAM-VEN-32", "RAM-VEN-64"])
        self.assertEqual(codes(text="wireless", specs={"wireless": ["yes"]}), ["KB-K2-BRN", "KB-K2-RED", "MOUSE-MX3S-GRY"])
        self.assertEqual(inventory.reservations().available("SSD-990P-1TB"), 30)
