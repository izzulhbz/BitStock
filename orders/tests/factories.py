"""Test data for the Orders module, built through the real services of both modules."""
import itertools
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.utils import timezone

from common.roles import CUSTOMER_SERVICE, OPERATIONS_MANAGER, SALES_STAFF, WAREHOUSE_STAFF
from inventory import container as inventory
from inventory.enums import TrackingMethod, TrustGroup
from inventory.tests.factories import general_type
from orders import container

PASSWORD = "test-pass-123"
ADDRESS = {"line1": "1 Test Road", "postal_code": "123456"}
_n = itertools.count(1)


def user(username: str, role: str) -> User:
    group, _ = Group.objects.get_or_create(name=role)
    u = User.objects.create_user(username, password=PASSWORD)
    u.groups.add(group)
    return u


def warehouse() -> User:
    return user(f"wh{next(_n)}", WAREHOUSE_STAFF)


def sales() -> User:
    return user(f"sales{next(_n)}", SALES_STAFF)


def service() -> User:
    return user(f"cs{next(_n)}", CUSTOMER_SERVICE)


def ops() -> User:
    return user(f"ops{next(_n)}", OPERATIONS_MANAGER)


def customer(name="Alice"):
    email = f"{name.lower()}{next(_n)}@example.com"
    return container.customers().register(name, email, "+65 9000 0000", PASSWORD, ADDRESS)


def sku(code: str, price: str, weight_g: int = 100, category: str = "STANDARD", serial: bool = False):
    product = inventory.catalogue().create_product(f"Product {code}", general_type(), None, category)
    tracking = TrackingMethod.SERIAL if serial else TrackingMethod.BATCH
    return inventory.catalogue().add_sku(product.pk, code, {}, weight_g, price, tracking, 0, 10)


def receive(code: str, qty: int, location: str = "A-01-01-A", serials: list[str] | None = None, days_ago: int = 1):
    staff = User.objects.filter(groups__name=WAREHOUSE_STAFF).first() or warehouse()
    supplier = inventory.suppliers().create(f"Supplier {next(_n)}", f"s{next(_n)}@example.com", 3, TrustGroup.QUICK_TURNAROUND)
    inventory.suppliers().link_sku(supplier.pk, code, "1.00")
    po = inventory.restock().create_po(supplier.pk, [{"sku_code": code, "qty": qty}], staff)
    inventory.restock().send_po(po.pk)
    extra = {"serials": serials} if serials else {"batch_no": f"B{next(_n)}"}
    return inventory.receiving().receive(
        po.pk, po.lines.first().pk, qty, location, staff, received_on=timezone.localdate() - timedelta(days=days_ago), **extra
    )


def place(cust, items, method="THREE_DAY", token="tok_visa", back_order=False):
    for code, qty in items:
        container.checkout().add_to_basket(cust, code, qty)
    return container.checkout().place_order(cust, method, cust.default_address().pk, token, back_order)


def reload(order):
    return container.order_repo.get(order.order_no)
