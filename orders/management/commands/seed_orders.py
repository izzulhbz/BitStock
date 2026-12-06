"""Load demo customers and orders, going through the real services.

Runs at the end of `python manage.py seed_demo`, after the Inventory data. It
leaves orders at different steps so every part of the flow can be tried:

    alice  order A  two RTX 4060 Ti 8GB cards, delivered; one is back as faulty, waiting for its refund
    alice  order B  a monitor and a mouse, paid, waiting in the pick queue
    bob    order C  USB-C cables, picked and packed: book a courier next
    alice  order D  holds every RTX 4060 Ti 16GB card
    bob    order E  a back-ordered RTX 4060 Ti 16GB: cancel order D and it is reserved
    walk-in order F thermal paste and a cable, collected in store

Demo users (password from DEMO_PASSWORD in .env):
    alice@example.com, bob@example.com  - Customers
    sales    - Sales Staff
    service  - Customer Service Staff
    ops      - Operations Manager
"""
import os

from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from common.roles import CUSTOMER_SERVICE, OPERATIONS_MANAGER, SALES_STAFF, WAREHOUSE_STAFF
from orders import container
from orders.defaults import ensure_delivery_rates
from orders.dtos import TrackingUpdate
from orders.models import Customer, DeliveryRate


class Command(BaseCommand):
    help = "Create demo customers and orders (run seed_demo first, which calls this)."

    def handle(self, *args, **options):
        if Customer.objects.exists():
            raise CommandError("Customers already exist. Run seed_demo --reset to start again.")
        password = os.getenv("DEMO_PASSWORD")
        if not password:
            raise CommandError("Set DEMO_PASSWORD in .env first.")
        ensure_delivery_rates(DeliveryRate)
        sales = self._user("sales", password, SALES_STAFF)
        self._user("service", password, CUSTOMER_SERVICE)
        self._user("ops", password, OPERATIONS_MANAGER)
        staff = User.objects.filter(groups__name=WAREHOUSE_STAFF).first() or self._user("staff", password, WAREHOUSE_STAFF)

        customers, checkout = container.customers(), container.checkout()
        fulfilment, shipping, returns = container.fulfilment(), container.shipping(), container.returns()

        alice = customers.register("Alice Tan", "alice@example.com", "+65 9123 4567", password,
                                   {"line1": "21 Kent Ridge Crescent", "line2": "#05-12", "postal_code": "119279"},
                                   check_password=False)
        bob = customers.register("Bob Lim", "bob@example.com", "+65 9876 5432", password,
                                 {"line1": "8 Marina View", "postal_code": "018960"}, check_password=False)
        customers.set_preferences(bob, channels=["EMAIL", "SMS"], frequency="DAILY_DIGEST")
        walk_in = customers.create_walk_in("Chen Wei", None, "+65 8111 2222", sales)

        def order(customer, items, method, back_order=False):
            for code, qty in items:
                checkout.add_to_basket(customer, code, qty)
            return checkout.place_order(customer, method, customer.default_address().pk, "tok_visa", back_order)

        # A: delivered, then a return for one graphics card
        a = order(alice, [("GPU-4060TI-8G", 2), ("PASTE-MX4-4G", 2)], "NEXT_DAY")
        self._ship(a, staff, fulfilment, shipping)
        ret = returns.request(alice, a.order_no, [{"line_no": 1, "qty": 1, "reason": "FAULTY"}])
        rl = ret.lines.first()
        a_line = container.orders().line_of(container.order_repo.get(a.order_no), 1)
        serial = container.stock().allocations(a_line.ref())[0].serial_no
        returns.receive(rl.pk, serial, staff)
        returns.inspect(rl.pk, "RESELLABLE", "Passes a stress test; box opened.", staff)

        # B: paid, in the pick queue
        b = order(alice, [("MON-DELL-27Q", 1), ("MOUSE-MX3S-GRY", 1)], "THREE_DAY")

        # C: picked and packed, ready for a courier
        c = order(bob, [("USBC-1M-BLK", 3)], "ONE_WEEK")
        self._pick_and_pack(c, staff, fulfilment)

        # D and E: D takes every 16GB card; E's line is back-ordered behind it
        order(alice, [("GPU-4060TI-16G", 4)], "THREE_DAY")
        order(bob, [("GPU-4060TI-16G", 1)], "NEXT_DAY", back_order=True)

        # F: in-store, collected now
        checkout.place_in_store(walk_in, sales, [("PASTE-MX4-4G", 1), ("USBC-1M-BLK", 1)], True, None, None, "tok_visa")

        self.stdout.write(self.style.SUCCESS(f"Demo orders loaded. Pick queue: {b.order_no} and more."))
        self.stdout.write("Customers alice@example.com and bob@example.com; staff sales, service, ops; password is DEMO_PASSWORD.")

    @staticmethod
    def _pick_and_pack(order, staff, fulfilment):
        pick_list = fulfilment.create_pick_list([order.order_no], staff)
        for pick in pick_list.in_walk_order():
            fulfilment.confirm_pick(pick.pk, pick.qty_to_pick, pick.serial_no, staff)
        lines = [line.line_no for line in order.lines.all()]
        weight = sum(line.weight_g() for line in order.lines.all()) + 150
        size = "S" if weight <= 1000 else "M" if weight <= 5000 else "L"
        return fulfilment.pack(order.order_no, lines, weight, size, staff)

    def _ship(self, order, staff, fulfilment, shipping):
        parcel = self._pick_and_pack(order, staff, fulfilment)
        parcel = shipping.book(parcel.pk, None, staff)
        shipping.mark_collected(parcel.pk, staff)
        for status in ("IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"):
            shipping.apply_tracking(TrackingUpdate(parcel.tracking_no, status, timezone.now()))

    @staticmethod
    def _user(username: str, password: str, role: str) -> User:
        group, _ = Group.objects.get_or_create(name=role)
        user, _ = User.objects.get_or_create(username=username)
        user.set_password(password)
        user.is_staff = role == OPERATIONS_MANAGER
        user.save()
        user.groups.set([group])
        return user
