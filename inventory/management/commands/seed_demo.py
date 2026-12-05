"""Load demo users and warehouse data, going through the real services.

    python manage.py seed_demo          # only into an empty database
    python manage.py seed_demo --reset  # wipe everything first

Demo users (password from DEMO_PASSWORD in .env):
    manager  - Inventory Manager
    staff    - Warehouse Staff
"""
import os
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from inventory import container
from inventory.enums import ProductCategory, TrackingMethod, TrustGroup
from inventory.models import Product, PurchaseOrder
from inventory.views.base import MANAGER, STAFF


class Command(BaseCommand):
    help = "Create demo users and sample electronics inventory."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Flush the database before seeding.")

    def handle(self, *args, **options):
        if options["reset"]:
            call_command("flush", interactive=False, verbosity=0)
        elif Product.objects.exists():
            raise CommandError("Data already exists. Run with --reset to start again.")

        password = os.getenv("DEMO_PASSWORD")
        if not password:
            raise CommandError("Set DEMO_PASSWORD in .env first.")
        manager = self._user("manager", password, MANAGER)
        staff = self._user("staff", password, STAFF)

        catalogue, suppliers, restock = container.catalogue(), container.suppliers(), container.restock()
        receiving, reservations = container.receiving(), container.reservations()
        today = timezone.localdate()

        # ---- catalogue
        pi = catalogue.create_product("Raspberry Pi 5", ProductCategory.STANDARD, "Single-board computer.")
        catalogue.add_sku(pi.pk, "RPI5-4GB", {"ram": "4GB"}, 46, "85.00", TrackingMethod.SERIAL, 2, 6)
        catalogue.add_sku(pi.pk, "RPI5-8GB", {"ram": "8GB"}, 46, "119.00", TrackingMethod.SERIAL, 3, 5)
        res = catalogue.create_product("Resistor 10k Ohm 1/4W", ProductCategory.STANDARD, "Through-hole, 1% tolerance.")
        catalogue.add_sku(res.pk, "RES-10K", {"pack": "loose"}, 1, "0.02", TrackingMethod.BATCH, 1000, 5000)
        usb = catalogue.create_product("USB-C Cable", ProductCategory.STANDARD, "USB 2.0, 60W.")
        catalogue.add_sku(usb.pk, "USBC-1M-BLK", {"length": "1m", "colour": "black"}, 30, "4.90", TrackingMethod.BATCH, 50, 200)
        catalogue.add_sku(usb.pk, "USBC-2M-WHT", {"length": "2m", "colour": "white"}, 45, "6.90", TrackingMethod.BATCH, 30, 100)
        lcd = catalogue.create_product("16x2 LCD Display", ProductCategory.FRAGILE, "HD44780, blue backlight.")
        catalogue.add_sku(lcd.pk, "LCD-1602", {"backlight": "blue"}, 35, "3.50", TrackingMethod.BATCH, 20, 50)
        lipo = catalogue.create_product("LiPo Battery 3.7V 2000mAh", ProductCategory.BATTERY, "JST-PH connector.")
        catalogue.add_sku(lipo.pk, "LIPO-2000", {"capacity": "2000mAh"}, 38, "9.80", TrackingMethod.BATCH, 25, 100)

        # ---- suppliers
        element = suppliers.create("Element Parts Co", "orders@elementparts.example", 14, TrustGroup.LONG_CREDIT)
        quick = suppliers.create("QuickChip Express", "sales@quickchip.example", 3, TrustGroup.QUICK_TURNAROUND)
        horizon = suppliers.create("New Horizon Components", "hello@newhorizon.example", 7, TrustGroup.NEW_UNTESTED)
        for code, cost in [("RES-10K", "0.008"), ("USBC-1M-BLK", "1.90"), ("LCD-1602", "1.40"), ("USBC-2M-WHT", "2.60")]:
            suppliers.link_sku(quick.pk, code, cost)
        for code, cost in [("RPI5-4GB", "62.00"), ("RPI5-8GB", "88.00"), ("LIPO-2000", "4.10"), ("RES-10K", "0.006")]:
            suppliers.link_sku(element.pk, code, cost)
        for code, cost in [("USBC-2M-WHT", "2.10"), ("LIPO-2000", "3.70")]:
            suppliers.link_sku(horizon.pk, code, cost)
        suppliers.set_preferred(quick.pk, "RES-10K")
        suppliers.set_preferred(element.pk, "LIPO-2000")

        # ---- PO 1: QuickChip, fully received (an older and a newer resistor batch)
        po1 = restock.create_po(
            quick.pk,
            [{"sku_code": "RES-10K", "qty": 8000}, {"sku_code": "USBC-1M-BLK", "qty": 200}, {"sku_code": "LCD-1602", "qty": 60}],
            staff,
        )
        restock.send_po(po1.pk)
        lines = {line.sku.code: line for line in po1.lines.all()}
        receiving.receive(po1.pk, lines["RES-10K"].pk, 5000, "A-01-01-A", staff, batch_no="R10K-2406", received_on=today - timedelta(days=200))
        receiving.receive(po1.pk, lines["RES-10K"].pk, 3000, "A-01-01-B", staff, batch_no="R10K-2410", received_on=today - timedelta(days=40))
        receiving.receive(po1.pk, lines["USBC-1M-BLK"].pk, 200, "B-02-01-A", staff, batch_no="UC1-2410", received_on=today - timedelta(days=40))
        receiving.receive(po1.pk, lines["LCD-1602"].pk, 60, "C-01-03-A", staff, batch_no="LCD-2408", received_on=today - timedelta(days=100))
        PurchaseOrder.objects.filter(pk=po1.pk).update(
            sent_at=timezone.now() - timedelta(days=45), received_at=timezone.now() - timedelta(days=40)
        )

        # ---- PO 2: Element Parts, partly received (Pis by serial number, some LiPo)
        po2 = restock.create_po(
            element.pk,
            [{"sku_code": "RPI5-4GB", "qty": 6}, {"sku_code": "RPI5-8GB", "qty": 4}, {"sku_code": "LIPO-2000", "qty": 100}],
            manager,
        )
        restock.send_po(po2.pk)
        lines = {line.sku.code: line for line in po2.lines.all()}
        receiving.receive(
            po2.pk, lines["RPI5-4GB"].pk, 6, "D-01-01-A", staff,
            serials=[f"RP5-4G-{n:04d}" for n in range(1, 7)], received_on=today - timedelta(days=20),
        )
        receiving.receive(
            po2.pk, lines["RPI5-8GB"].pk, 4, "D-01-01-B", staff,
            serials=[f"RP5-8G-{n:04d}" for n in range(1, 5)], received_on=today - timedelta(days=20),
        )
        receiving.receive(po2.pk, lines["LIPO-2000"].pk, 60, "E-01-02-A", staff, batch_no="LP2K-2411", received_on=today - timedelta(days=10))

        # ---- PO 3: New untested supplier, still a draft that needs approval
        restock.create_po(horizon.pk, [{"sku_code": "USBC-2M-WHT", "qty": 100}], staff)

        # ---- Orders activity through the contracts
        reservations.reserve("ORD-1001-1", "RES-10K", 300)
        reservations.commit("ORD-1001-1")
        reservations.reserve("ORD-1002-1", "RPI5-4GB", 1)
        reservations.reserve("ORD-1003-1", "RPI5-8GB", 2)  # drops to the reorder point: low-stock alert

        self.stdout.write(self.style.SUCCESS("Demo data loaded."))
        self.stdout.write("Users: 'manager' (Inventory Manager) and 'staff' (Warehouse Staff); password is DEMO_PASSWORD.")

    @staticmethod
    def _user(username: str, password: str, role: str) -> User:
        group, _ = Group.objects.get_or_create(name=role)
        user, _ = User.objects.get_or_create(username=username)
        user.set_password(password)
        user.is_staff = role == MANAGER  # managers may also browse the Django admin
        user.save()
        user.groups.set([group])
        return user
