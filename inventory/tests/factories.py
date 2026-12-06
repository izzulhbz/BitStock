"""Small helpers that build test data through the real services."""
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.utils import timezone

from inventory import container
from inventory.enums import ProductCategory, TrackingMethod, TrustGroup
from inventory.models import ProductType
from inventory.views.base import MANAGER, STAFF

PASSWORD = "test-pass-123"


def user(username: str, role: str) -> User:
    group, _ = Group.objects.get_or_create(name=role)
    u = User.objects.create_user(username, password=PASSWORD)
    u.groups.add(group)
    return u


def manager() -> User:
    return user("mgr", MANAGER)


def staff() -> User:
    return user("stf", STAFF)


def general_type(slug: str = "general") -> str:
    """A product type for test products (created once per test); returns its slug."""
    if not ProductType.objects.filter(slug=slug).exists():
        container.catalogue().create_type(slug, slug.replace("-", " ").title())
    return slug


def batch_sku(code="RES-10K", reorder_point=10, category=ProductCategory.STANDARD):
    product = container.catalogue().create_product(f"Product {code}", general_type(), None, category)
    return container.catalogue().add_sku(product.pk, code, {}, 1, "0.05", TrackingMethod.BATCH, reorder_point, 100)


def serial_sku(code="RPI5-4GB", reorder_point=1):
    product = container.catalogue().create_product(f"Product {code}", general_type(), None, ProductCategory.STANDARD)
    return container.catalogue().add_sku(product.pk, code, {}, 46, "85.00", TrackingMethod.SERIAL, reorder_point, 5)


def supplier(name="QuickChip", trust=TrustGroup.QUICK_TURNAROUND, lead=3):
    return container.suppliers().create(name, f"{name.lower()}@example.com", lead, trust)


def sent_po(supplier_obj, sku_code: str, qty: int, by: User):
    container.suppliers().link_sku(supplier_obj.pk, sku_code, "1.00")
    po = container.restock().create_po(supplier_obj.pk, [{"sku_code": sku_code, "qty": qty}], by)
    container.restock().send_po(po.pk)
    return po


def receive_batch(po, qty, location, by, batch_no, days_ago=0):
    line = po.lines.first()
    return container.receiving().receive(
        po.pk, line.pk, qty, location, by, batch_no=batch_no, received_on=timezone.localdate() - timedelta(days=days_ago)
    )[0]
