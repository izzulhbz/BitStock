"""Entity and pricing rules that need no services."""
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase, TestCase

from common.errors import Conflict, DomainError
from orders import pricing
from orders.enums import Grade, LineStatus, OrderStatus, ReturnStage
from orders.models import Customer, NotificationPreference, Order, OrderLine, ReturnLine

SGT = ZoneInfo("Asia/Singapore")


class PricingTests(SimpleTestCase):
    def test_gst_rounds_half_up_once(self):
        self.assertEqual(pricing.gst_on(Decimal("10.05")), Decimal("0.90"))  # 0.9045
        self.assertEqual(pricing.with_gst(Decimal("85.00")), Decimal("92.65"))

    def test_next_day_cut_off_and_weekends(self):
        wed_morning = datetime(2026, 12, 2, 10, 0, tzinfo=SGT)
        wed_evening = datetime(2026, 12, 2, 15, 0, tzinfo=SGT)
        friday_evening = datetime(2026, 12, 4, 16, 0, tzinfo=SGT)
        self.assertEqual(pricing.promised_date("NEXT_DAY", wed_morning).isoformat(), "2026-12-03")
        self.assertEqual(pricing.promised_date("NEXT_DAY", wed_evening).isoformat(), "2026-12-04")
        self.assertEqual(pricing.promised_date("NEXT_DAY", friday_evening).isoformat(), "2026-12-08")  # Tuesday

    def test_three_day_and_one_week(self):
        friday = datetime(2026, 12, 4, 9, 0, tzinfo=SGT)
        self.assertEqual(pricing.promised_date("THREE_DAY", friday).isoformat(), "2026-12-09")
        self.assertEqual(pricing.promised_date("ONE_WEEK", friday).isoformat(), "2026-12-11")
        self.assertIsNone(pricing.promised_date("", friday))

    def test_ids_round_trip(self):
        self.assertEqual(Order.pk_from("100042"), 42)
        self.assertEqual(Order.pk_from("ORD-100042"), 42)
        self.assertIsNone(Order.pk_from("42"))
        self.assertEqual(Customer.pk_from("C00007"), 7)
        self.assertIsNone(Customer.pk_from("bob"))


class OrderStatusTests(TestCase):
    def make(self, *statuses):
        customer = Customer.objects.create(name="X", phone="1")
        order = Order.objects.create(customer=customer, channel="ONLINE", status=OrderStatus.PAID)
        for n, status in enumerate(statuses, start=1):
            OrderLine.objects.create(order=order, line_no=n, sku_code=f"S{n}", sku_name="s", category="STANDARD",
                                     unit_price=Decimal("10.00"), unit_weight_g=1, qty=1, status=status)
        return Order.objects.prefetch_related("lines").get(pk=order.pk)

    def test_status_follows_lines(self):
        S = LineStatus
        self.assertEqual(self.make(S.RESERVED, S.RESERVED).derived_status(), OrderStatus.PAID)
        self.assertEqual(self.make(S.PICKED, S.RESERVED).derived_status(), OrderStatus.PICKING)
        self.assertEqual(self.make(S.PACKED, S.CANCELLED).derived_status(), OrderStatus.PACKED)  # FR-FL-08
        self.assertEqual(self.make(S.DESPATCHED, S.PACKED).derived_status(), OrderStatus.PARTLY_DESPATCHED)
        self.assertEqual(self.make(S.DESPATCHED, S.DELIVERED).derived_status(), OrderStatus.DESPATCHED)
        self.assertEqual(self.make(S.DELIVERED, S.UNOBTAINABLE).derived_status(), OrderStatus.DELIVERED)
        self.assertEqual(self.make(S.CANCELLED, S.UNOBTAINABLE).derived_status(), OrderStatus.CANCELLED)

    def test_despatched_line_cannot_be_cancelled(self):
        order = self.make(LineStatus.DESPATCHED)
        with self.assertRaises(Conflict):  # BR-03
            order.lines.first().cancel()

    def test_return_stages_cannot_be_skipped(self):
        line = ReturnLine(stage=ReturnStage.RECEIVED)
        with self.assertRaises(Conflict):
            line.advance(ReturnStage.REFUND)
        line.advance(ReturnStage.INSPECTION)
        line.grade = Grade.UNFIT
        line.advance(ReturnStage.REFUND)
        with self.assertRaises(Conflict):  # unfit units do not go to repackaging
            line.advance(ReturnStage.REPACKAGING)
        line.advance(ReturnStage.CLOSED)

    def test_preferences_reject_unknown_values(self):
        prefs = NotificationPreference()
        with self.assertRaises(DomainError):
            prefs.update(channels=["PIGEON"])
        with self.assertRaises(DomainError):
            prefs.update(events=["CONFIRMED"])  # receipts cannot be switched off
        prefs.update(channels=["SMS", "EMAIL"], frequency="DAILY_DIGEST")
        self.assertEqual(prefs.channels, ["EMAIL", "SMS"])
