"""Entity and rule tests that need no database."""
from datetime import date

from django.test import SimpleTestCase

from inventory.enums import ShippingMode, StockStatus
from inventory.errors import Conflict, DomainError
from inventory.handling import rule_for
from inventory.models import BatchStock, CountLine, SerialisedStock, band_for_age, validate_location_code
from inventory.services.reservation import ReservationService


class LocationCodeTests(SimpleTestCase):
    def test_valid_code_is_normalised(self):
        self.assertEqual(validate_location_code(" a-03-02-b "), "A-03-02-B")

    def test_malformed_code_is_rejected(self):
        for bad in ["", "A-3-2-B", "shelf 4", "A-03-02"]:
            with self.subTest(bad=bad), self.assertRaises(DomainError):
                validate_location_code(bad)


class HandlingRuleTests(SimpleTestCase):
    def test_battery_cannot_fly(self):
        self.assertFalse(rule_for("BATTERY").can_ship_by(ShippingMode.AIR))
        self.assertTrue(rule_for("BATTERY").can_ship_by(ShippingMode.ROAD))

    def test_fragile_cannot_go_by_sea(self):
        self.assertEqual(rule_for("FRAGILE").allowed_modes(), ["AIR", "ROAD"])


class AgeBandTests(SimpleTestCase):
    def test_bands(self):
        self.assertEqual(
            [band_for_age(d) for d in (0, 30, 31, 90, 91, 180, 181)],
            ["0-30", "0-30", "31-90", "31-90", "91-180", "91-180", "180+"],
        )


class BatchStockTests(SimpleTestCase):
    def batch(self, on_hand=10, reserved=0):
        return BatchStock(batch_no="B1", qty_on_hand=on_hand, qty_reserved=reserved, status=StockStatus.AVAILABLE)

    def test_reserve_and_ship(self):
        b = self.batch()
        b.reserve(4)
        self.assertEqual(b.available_qty(), 6)
        b.ship(4)
        self.assertEqual((b.qty_on_hand, b.qty_reserved), (6, 0))

    def test_cannot_over_reserve(self):
        with self.assertRaises(Conflict):
            self.batch(on_hand=3).reserve(4)

    def test_write_off_protects_reserved_stock(self):
        b = self.batch(on_hand=10, reserved=8)
        with self.assertRaises(Conflict):
            b.write_off(3)
        b.write_off(2)
        self.assertEqual(b.qty_on_hand, 8)

    def test_quarantined_stock_is_not_available(self):
        b = self.batch()
        b.quarantine()
        self.assertEqual(b.available_qty(), 0)


class SerialisedStockTests(SimpleTestCase):
    def test_lifecycle(self):
        u = SerialisedStock(serial_no="S1", status=StockStatus.AVAILABLE)
        u.reserve(1)
        u.ship(1)
        self.assertEqual(u.status, StockStatus.SHIPPED)
        u.add(1)  # returned and restocked
        self.assertEqual(u.status, StockStatus.AVAILABLE)

    def test_qty_must_be_one(self):
        with self.assertRaises(DomainError):
            SerialisedStock(serial_no="S1", status=StockStatus.AVAILABLE).reserve(2)


class AllocationTests(SimpleTestCase):
    def test_oldest_received_first(self):
        old = BatchStock(pk=1, batch_no="OLD", qty_on_hand=5, received_on=date(2026, 1, 1), status=StockStatus.AVAILABLE)
        new = BatchStock(pk=2, batch_no="NEW", qty_on_hand=5, received_on=date(2026, 6, 1), status=StockStatus.AVAILABLE)
        picked = ReservationService._allocate_oldest_first([new, old], 7)
        self.assertEqual([(u.batch_no, q) for u, q in picked], [("OLD", 5), ("NEW", 2)])


class CountLineTests(SimpleTestCase):
    def test_variance(self):
        self.assertEqual(CountLine(system_qty=10, counted_qty=7).variance(), -3)
        self.assertIsNone(CountLine(system_qty=10).variance())
