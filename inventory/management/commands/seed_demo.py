"""Load demo users and a computer-parts warehouse, going through the real services.

    python manage.py seed_demo          # only into an empty database
    python manage.py seed_demo --reset  # wipe everything first

Demo users (password from DEMO_PASSWORD in .env):
    manager  - Inventory Manager
    staff    - Warehouse Staff
The Orders module's seed_orders runs afterwards and adds customers and orders.
"""
import os
from datetime import timedelta

from django.apps import apps
from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from inventory import container
from inventory.enums import ProductCategory, TrackingMethod, TrustGroup
from inventory.models import Product, PurchaseOrder
from inventory.views.base import MANAGER, STAFF


N, T, B = "NUMBER", "TEXT", "BOOLEAN"
SERIAL, BATCH = TrackingMethod.SERIAL, TrackingMethod.BATCH
STANDARD, FRAGILE, BATTERY = ProductCategory.STANDARD, ProductCategory.FRAGILE, ProductCategory.BATTERY

# slug, name, parent, spec fields as (key, label, kind, unit, filterable)
TYPES = [
    ("components", "Components", None, []),
    ("processors", "Processors", "components",
     [("socket", "Socket", T, "", True), ("cores", "Cores", N, "", True), ("boost_ghz", "Boost clock", N, "GHz", False)]),
    ("graphics-cards", "Graphics cards", "components",
     [("chipset", "Chipset", T, "", True), ("vram_gb", "Video memory", N, "GB", True), ("length_mm", "Card length", N, "mm", False)]),
    ("memory", "Memory", "components",
     [("memory_type", "Type", T, "", True), ("capacity_gb", "Capacity", N, "GB", True), ("speed_mts", "Speed", N, "MT/s", True),
      ("modules", "Modules", T, "", False)]),
    ("storage", "Storage", "components",
     [("interface", "Interface", T, "", True), ("capacity_gb", "Capacity", N, "GB", True), ("form_factor", "Form factor", T, "", False)]),
    ("power-supplies", "Power supplies", "components",
     [("wattage_w", "Wattage", N, "W", True), ("efficiency", "Efficiency", T, "", True), ("modular", "Fully modular", B, "", True)]),
    ("peripherals", "Peripherals", None, []),
    ("monitors", "Monitors", "peripherals",
     [("size_in", "Screen size", N, "in", True), ("resolution", "Resolution", T, "", True), ("refresh_hz", "Refresh rate", N, "Hz", True),
      ("panel", "Panel", T, "", True)]),
    ("keyboards", "Keyboards", "peripherals",
     [("switch", "Switches", T, "", True), ("layout", "Layout", T, "", True), ("wireless", "Wireless", B, "", True)]),
    ("mice", "Mice", "peripherals",
     [("wireless", "Wireless", B, "", True), ("dpi", "Sensor", N, "DPI", False), ("buttons", "Buttons", N, "", False)]),
    ("accessories", "Accessories", None, []),
    ("cables", "Cables", "accessories",
     [("connector", "Connector", T, "", True), ("length_m", "Length", N, "m", True), ("colour", "Colour", T, "", True),
      ("power_w", "Power", N, "W", False)]),
    ("thermal-paste", "Thermal paste", "accessories", [("weight_g", "Weight", N, "g", False)]),
]

BRANDS = ["AMD", "Arctic", "Corsair", "Dell", "Intel", "Keychron", "Logitech", "MSI", "Samsung", "Ugreen"]

# name, type, brand, category, specs, warranty months, description,
#   SKUs as (code, variant, weight g, price, tracking, reorder point, reorder qty)
# The first product is product 1 in Postman; the orders seed uses the graphics cards, paste, cables, monitor and mouse.
PRODUCTS = [
    ("Corsair Vengeance DDR5 Desktop Memory", "memory", "Corsair", STANDARD, {"memory_type": "DDR5", "speed_mts": 6000}, 60,
     "Two-module kit with an Intel XMP 3.0 profile.",
     [("RAM-VEN-32", {"capacity_gb": 32, "modules": "2 x 16GB"}, 80, "139.00", BATCH, 5, 20),
      ("RAM-VEN-64", {"capacity_gb": 64, "modules": "2 x 32GB"}, 80, "259.00", BATCH, 3, 10)]),
    ("MSI GeForce RTX 4060 Ti Ventus 2X", "graphics-cards", "MSI", STANDARD, {"chipset": "GeForce RTX 4060 Ti", "length_mm": 199}, 36,
     "Dual-fan card for 1080p and 1440p gaming.",
     [("GPU-4060TI-8G", {"vram_gb": 8}, 1100, "439.00", SERIAL, 2, 6),
      ("GPU-4060TI-16G", {"vram_gb": 16}, 1100, "599.00", SERIAL, 3, 5)]),
    ("Arctic MX-4 Thermal Paste", "thermal-paste", "Arctic", STANDARD, {"weight_g": 4}, 0,
     "Carbon-based compound for CPU and GPU coolers.",
     [("PASTE-MX4-4G", {}, 10, "9.90", BATCH, 100, 300)]),
    ("Ugreen USB-C to USB-C Cable 100W", "cables", "Ugreen", STANDARD, {"connector": "USB-C to USB-C", "power_w": 100}, 12,
     "Braided, USB 2.0 data, 100W charging.",
     [("USBC-1M-BLK", {"length_m": 1, "colour": "Black"}, 40, "12.90", BATCH, 50, 200),
      ("USBC-2M-WHT", {"length_m": 2, "colour": "White"}, 60, "15.90", BATCH, 30, 100)]),
    ("Dell 27 QHD Monitor", "monitors", "Dell", FRAGILE,
     {"size_in": 27, "resolution": "2560 x 1440", "refresh_hz": 100, "panel": "IPS"}, 36,
     "Thin-bezel IPS monitor with built-in speakers.",
     [("MON-DELL-27Q", {}, 6500, "329.00", SERIAL, 3, 10)]),
    ("Logitech MX Master 3S Wireless Mouse", "mice", "Logitech", BATTERY, {"wireless": True, "dpi": 8000, "buttons": 7}, 12,
     "Quiet clicks, USB-C rechargeable lithium battery.",
     [("MOUSE-MX3S-GRY", {}, 141, "139.00", BATCH, 25, 100)]),
    ("AMD Ryzen 7 7800X3D", "processors", "AMD", STANDARD, {"socket": "AM5", "cores": 8, "boost_ghz": 5.0}, 36,
     "Eight cores with 3D V-Cache, for gaming.",
     [("CPU-R7-7800X3D", {}, 300, "579.00", SERIAL, 2, 5)]),
    ("Intel Core i5-14600K", "processors", "Intel", STANDARD, {"socket": "LGA1700", "cores": 14, "boost_ghz": 5.3}, 36,
     "Six performance and eight efficient cores, unlocked.",
     [("CPU-I5-14600K", {}, 300, "409.00", SERIAL, 2, 5)]),
    ("MSI Radeon RX 7600 Mech 2X", "graphics-cards", "MSI", STANDARD, {"chipset": "Radeon RX 7600", "vram_gb": 8, "length_mm": 235}, 36,
     "Dual-fan card for 1080p gaming.",
     [("GPU-RX7600-8G", {}, 1000, "389.00", SERIAL, 2, 4)]),
    ("Samsung 990 Pro NVMe SSD", "storage", "Samsung", STANDARD, {"interface": "NVMe PCIe 4.0", "form_factor": "M.2 2280"}, 60,
     "Up to 7,450 MB/s sequential reads.",
     [("SSD-990P-1TB", {"capacity_gb": 1000}, 60, "189.00", BATCH, 10, 30),
      ("SSD-990P-2TB", {"capacity_gb": 2000}, 60, "299.00", BATCH, 5, 15)]),
    ("Corsair RM850x Power Supply", "power-supplies", "Corsair", STANDARD,
     {"wattage_w": 850, "efficiency": "80 Plus Gold", "modular": True}, 120,
     "Quiet, fully modular ATX power supply.",
     [("PSU-RM850X", {}, 2500, "199.00", BATCH, 4, 10)]),
    ("Keychron K2 Wireless Mechanical Keyboard", "keyboards", "Keychron", BATTERY, {"layout": "75%", "wireless": True}, 12,
     "Bluetooth or USB-C, hot-swappable, rechargeable battery.",
     [("KB-K2-RED", {"switch": "Gateron Red"}, 900, "129.00", BATCH, 8, 25),
      ("KB-K2-BRN", {"switch": "Gateron Brown"}, 900, "129.00", BATCH, 8, 25)]),
]

# Stocked through PO 4: code, unit cost from Apex, qty received, location, serial number prefix (None for batches)
STOCKED_RANGE = [
    ("RAM-VEN-32", "104.00", 20, "F-01-01-A", None),
    ("RAM-VEN-64", "196.00", 10, "F-01-01-B", None),
    ("CPU-R7-7800X3D", "462.00", 5, "F-01-02-A", "R77800"),
    ("CPU-I5-14600K", "318.00", 5, "F-01-02-B", "I514600"),
    ("GPU-RX7600-8G", "301.00", 4, "D-02-01-A", "MSRX76"),
    ("SSD-990P-1TB", "142.00", 30, "F-02-01-A", None),
    ("SSD-990P-2TB", "226.00", 15, "F-02-01-B", None),
    ("PSU-RM850X", "151.00", 10, "G-01-01-A", None),
    ("KB-K2-RED", "92.00", 25, "G-02-01-A", None),
    ("KB-K2-BRN", "92.00", 25, "G-02-01-B", None),
]


class Command(BaseCommand):
    help = "Create demo users and a sample computer-parts inventory."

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
        receiving = container.receiving()
        today = timezone.localdate()

        # ---- catalogue: computer parts and peripherals
        self._catalogue(catalogue)

        # ---- suppliers
        apex = suppliers.create("Apex Computer Distribution", "orders@apexdistribution.example", 14, TrustGroup.LONG_CREDIT)
        quick = suppliers.create("QuickByte Express", "sales@quickbyte.example", 3, TrustGroup.QUICK_TURNAROUND)
        horizon = suppliers.create("New Horizon Components", "hello@newhorizon.example", 7, TrustGroup.NEW_UNTESTED)
        for code, cost in [("PASTE-MX4-4G", "4.20"), ("USBC-1M-BLK", "5.10"), ("MON-DELL-27Q", "236.00"), ("USBC-2M-WHT", "6.40")]:
            suppliers.link_sku(quick.pk, code, cost)
        for code, cost in [("GPU-4060TI-8G", "352.00"), ("GPU-4060TI-16G", "478.00"), ("MOUSE-MX3S-GRY", "92.00"),
                           ("PASTE-MX4-4G", "3.60"), *[(code, cost) for code, cost, *_ in STOCKED_RANGE]]:
            suppliers.link_sku(apex.pk, code, cost)
        for code, cost in [("USBC-2M-WHT", "5.20"), ("MOUSE-MX3S-GRY", "84.00")]:
            suppliers.link_sku(horizon.pk, code, cost)
        suppliers.set_preferred(quick.pk, "PASTE-MX4-4G")
        suppliers.set_preferred(apex.pk, "MOUSE-MX3S-GRY")

        # ---- PO 1: QuickByte, fully received (an older and a newer paste batch, monitors by serial number)
        po1 = restock.create_po(
            quick.pk,
            [{"sku_code": "PASTE-MX4-4G", "qty": 500}, {"sku_code": "USBC-1M-BLK", "qty": 200}, {"sku_code": "MON-DELL-27Q", "qty": 12}],
            staff,
        )
        restock.send_po(po1.pk)
        lines = {line.sku.code: line for line in po1.lines.all()}
        receiving.receive(po1.pk, lines["PASTE-MX4-4G"].pk, 300, "A-01-01-A", staff, batch_no="MX4-2406", received_on=today - timedelta(days=200))
        receiving.receive(po1.pk, lines["PASTE-MX4-4G"].pk, 200, "A-01-01-B", staff, batch_no="MX4-2410", received_on=today - timedelta(days=40))
        receiving.receive(po1.pk, lines["USBC-1M-BLK"].pk, 200, "B-02-01-A", staff, batch_no="UC1-2410", received_on=today - timedelta(days=40))
        receiving.receive(
            po1.pk, lines["MON-DELL-27Q"].pk, 12, "C-01-03-A", staff,
            serials=[f"DL27Q-{n:04d}" for n in range(1, 13)], received_on=today - timedelta(days=100),
        )
        PurchaseOrder.objects.filter(pk=po1.pk).update(
            sent_at=timezone.now() - timedelta(days=45), received_at=timezone.now() - timedelta(days=40)
        )

        # ---- PO 2: Apex, partly received (graphics cards by serial number, some mice)
        po2 = restock.create_po(
            apex.pk,
            [{"sku_code": "GPU-4060TI-8G", "qty": 6}, {"sku_code": "GPU-4060TI-16G", "qty": 4}, {"sku_code": "MOUSE-MX3S-GRY", "qty": 100}],
            manager,
        )
        restock.send_po(po2.pk)
        lines = {line.sku.code: line for line in po2.lines.all()}
        receiving.receive(
            po2.pk, lines["GPU-4060TI-8G"].pk, 6, "D-01-01-A", staff,
            serials=[f"MS46T8-{n:04d}" for n in range(1, 7)], received_on=today - timedelta(days=20),
        )
        receiving.receive(
            po2.pk, lines["GPU-4060TI-16G"].pk, 4, "D-01-01-B", staff,
            serials=[f"MS46T16-{n:04d}" for n in range(1, 5)], received_on=today - timedelta(days=20),
        )
        receiving.receive(po2.pk, lines["MOUSE-MX3S-GRY"].pk, 60, "E-01-02-A", staff, batch_no="MX3S-2411", received_on=today - timedelta(days=10))

        # ---- PO 3: New untested supplier, still a draft that needs approval
        restock.create_po(horizon.pk, [{"sku_code": "USBC-2M-WHT", "qty": 100}], staff)

        # ---- PO 4: Apex, fully received: the rest of the range
        po4 = restock.create_po(apex.pk, [{"sku_code": code, "qty": qty} for code, _, qty, *_ in STOCKED_RANGE], manager)
        restock.send_po(po4.pk)
        lines = {line.sku.code: line for line in po4.lines.all()}
        for code, _, qty, location, serial_prefix in STOCKED_RANGE:
            stock = {"serials": [f"{serial_prefix}-{n:04d}" for n in range(1, qty + 1)]} if serial_prefix else {"batch_no": f"{code}-2411"}
            receiving.receive(po4.pk, lines[code].pk, qty, location, staff, received_on=today - timedelta(days=30), **stock)
        PurchaseOrder.objects.filter(pk=po4.pk).update(
            sent_at=timezone.now() - timedelta(days=35), received_at=timezone.now() - timedelta(days=30)
        )

        self.stdout.write(self.style.SUCCESS("Demo inventory loaded."))
        self.stdout.write("Users: 'manager' (Inventory Manager) and 'staff' (Warehouse Staff); password is DEMO_PASSWORD.")

        # ---- Orders module: customers and orders, which reserve stock through the contracts
        if apps.is_installed("orders"):
            call_command("seed_orders", stdout=self.stdout)

    @staticmethod
    def _catalogue(catalogue) -> None:
        """Product types with their spec fields, brands, and the products with their SKUs."""
        for order, (slug, name, parent, fields) in enumerate(TYPES):
            spec_fields = [dict(zip(("key", "label", "kind", "unit", "filterable"), f)) for f in fields]
            catalogue.create_type(slug, name, parent, spec_fields, sort_order=order)
        for brand in BRANDS:
            catalogue.create_brand(brand)
        for name, type_slug, brand, category, specs, warranty, description, skus in PRODUCTS:
            product = catalogue.create_product(name, type_slug, brand, category, specs, warranty, description)
            for code, variant, weight_g, price, tracking, reorder_point, reorder_qty in skus:
                catalogue.add_sku(product.pk, code, variant, weight_g, price, tracking, reorder_point, reorder_qty)

    @staticmethod
    def _user(username: str, password: str, role: str) -> User:
        group, _ = Group.objects.get_or_create(name=role)
        user, _ = User.objects.get_or_create(username=username)
        user.set_password(password)
        user.is_staff = role == MANAGER  # managers may also browse the Django admin
        user.save()
        user.groups.set([group])
        return user
