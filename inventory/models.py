"""Entities from the class diagram.

Each entity keeps its own rules: fields that have rules attached (status,
quantities) are changed only through the entity's methods, never set directly
by services or views.
"""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import F, Sum
from django.utils import timezone

from .enums import (
    AdjustmentReason,
    CountStatus,
    MovementType,
    POStatus,
    ProductCategory,
    ReservationStatus,
    SpecKind,
    StockStatus,
    TrackingMethod,
    TrustGroup,
)
from .errors import Conflict, DomainError
from .handling import HandlingRule, rule_for

# ---------------------------------------------------------------- locations
# A location is a code in the form zone-aisle-shelf-bin, e.g. A-03-02-B (FR-LR-01).
LOCATION_CODE_RE = re.compile(r"^[A-Z]{1,2}-\d{2}-\d{2}-[A-Z0-9]{1,2}$")
location_code_validator = RegexValidator(LOCATION_CODE_RE, "Use zone-aisle-shelf-bin, e.g. A-03-02-B.")


def validate_location_code(code: str) -> str:
    """Normalise and check a location code; raise DomainError if it is malformed."""
    cleaned = (code or "").strip().upper()
    if not LOCATION_CODE_RE.match(cleaned):
        raise DomainError(
            f"Invalid location code '{code}'. Use zone-aisle-shelf-bin, e.g. A-03-02-B.",
            field="location_code",
        )
    return cleaned


AGE_BANDS = ((30, "0-30"), (90, "31-90"), (180, "91-180"))


def band_for_age(days: int) -> str:
    for limit, label in AGE_BANDS:
        if days <= limit:
            return label
    return "180+"


# ---------------------------------------------------------------- catalogue
SPEC_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
TRUE_WORDS, FALSE_WORDS = {"true", "yes"}, {"false", "no"}


def spec_json(value):
    """A parsed spec value as stored in JSON: numbers become int or float."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def spec_match_text(value) -> str:
    """Normalise a stored spec value or a filter value so the two compare equal (16 == "16", True == "yes")."""
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value).strip().lower()
    if text in TRUE_WORDS:
        return "true"
    if text in FALSE_WORDS:
        return "false"
    try:
        number = Decimal(text)
    except InvalidOperation:
        return text
    return format(number.normalize(), "f") if number.is_finite() else text


class Brand(models.Model):
    name = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class ProductType(models.Model):
    """A node in the category tree, e.g. Components > Graphics cards. Spec fields pass down to child types."""

    slug = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=80)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name

    def path(self) -> list["ProductType"]:
        """This type and its ancestors, root first."""
        chain, node = [], self
        while node is not None and len(chain) < 20:
            chain.append(node)
            node = node.parent
        return chain[::-1]

    def all_spec_fields(self) -> list["SpecField"]:
        """Own spec fields plus inherited ones; a child's field replaces a parent's field with the same key."""
        fields: dict[str, SpecField] = {}
        for node in self.path():
            for field in node.spec_fields.all():
                fields[field.key] = field
        return list(fields.values())

    def subtree(self) -> list["ProductType"]:
        """This type and every type below it."""
        children: dict[int | None, list[ProductType]] = {}
        for t in ProductType.objects.all():
            children.setdefault(t.parent_id, []).append(t)
        out, todo = [], [self]
        while todo:
            node = todo.pop(0)
            out.append(node)
            todo.extend(children.get(node.pk, []))
        return out


class SpecField(models.Model):
    """One attribute a product type records, e.g. VRAM in GB for graphics cards."""

    product_type = models.ForeignKey(ProductType, on_delete=models.CASCADE, related_name="spec_fields")
    key = models.CharField(max_length=40, validators=[RegexValidator(SPEC_KEY_RE.pattern, "Use lower case letters, digits and _.")])
    label = models.CharField(max_length=80)
    kind = models.CharField(max_length=10, choices=SpecKind.choices, default=SpecKind.TEXT)
    unit = models.CharField(max_length=20, blank=True)
    filterable = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "key"]
        constraints = [models.UniqueConstraint(fields=["product_type", "key"], name="unique_spec_key_per_type")]

    def __str__(self) -> str:
        return f"{self.product_type.slug}.{self.key}"

    def parse(self, value) -> str | Decimal | bool:
        """Check one value against this field's kind and return it in its proper type."""
        field = f"specs.{self.key}"
        if self.kind == SpecKind.NUMBER:
            if isinstance(value, bool):
                raise DomainError(f"'{self.label}' must be a number.", field=field)
            try:
                number = Decimal(str(value).strip())
            except InvalidOperation:
                raise DomainError(f"'{self.label}' must be a number.", field=field) from None
            if not number.is_finite():
                raise DomainError(f"'{self.label}' must be a number.", field=field)
            return number
        if self.kind == SpecKind.BOOLEAN:
            if isinstance(value, bool):
                return value
            text = str(value).strip().lower()
            if text in TRUE_WORDS:
                return True
            if text in FALSE_WORDS:
                return False
            raise DomainError(f"'{self.label}' must be true or false.", field=field)
        if isinstance(value, (dict, list)) or value is None or not str(value).strip():
            raise DomainError(f"'{self.label}' must be text.", field=field)
        return str(value).strip()


class Product(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    product_type = models.ForeignKey(ProductType, on_delete=models.PROTECT, related_name="products")
    brand = models.ForeignKey(Brand, null=True, blank=True, on_delete=models.PROTECT, related_name="products")
    category = models.CharField(max_length=20, choices=ProductCategory.choices)
    specs = models.JSONField(default=dict, blank=True)
    warranty_months = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def handling_rule(self) -> HandlingRule:
        return rule_for(self.category)

    def deactivate(self) -> None:
        self.is_active = False


class Sku(models.Model):
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="skus")
    code = models.CharField(max_length=50, unique=True)
    variant = models.JSONField(default=dict, blank=True)
    unit_weight_g = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    tracking = models.CharField(max_length=10, choices=TrackingMethod.choices)
    reorder_point = models.PositiveIntegerField(default=0)
    reorder_qty = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]

    def __str__(self) -> str:
        return self.code

    @property
    def is_sellable(self) -> bool:
        """A SKU counts as inactive whenever its product is inactive."""
        return self.is_active and self.product.is_active

    def specs(self) -> dict:
        """The product's specs with this SKU's variant on top (a 32GB kit overrides the product's capacity)."""
        return {**(self.product.specs or {}), **(self.variant or {})}

    def available_qty(self) -> int:
        batch = (
            BatchStock.objects.filter(sku=self, status=StockStatus.AVAILABLE)
            .aggregate(total=Sum(F("qty_on_hand") - F("qty_reserved")))["total"]
            or 0
        )
        serial = SerialisedStock.objects.filter(sku=self, status=StockStatus.AVAILABLE).count()
        return int(batch) + serial

    def needs_reorder(self) -> bool:
        return self.is_sellable and self.available_qty() <= self.reorder_point

    def deactivate(self) -> None:
        self.is_active = False


# ---------------------------------------------------------------- stock
class StockUnit(models.Model):
    """Abstract in the design: stock of one SKU at one location.

    Stored with multi-table inheritance so that allocations and movements can
    point at any kind of stock unit. Always work with the subclass (see leaf()).
    """

    sku = models.ForeignKey(Sku, on_delete=models.PROTECT, related_name="units")
    location_code = models.CharField(max_length=12, validators=[location_code_validator])
    received_on = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=12, choices=StockStatus.choices, default=StockStatus.AVAILABLE)

    class Meta:
        indexes = [models.Index(fields=["location_code"]), models.Index(fields=["status"])]

    @property
    def unit_ref(self) -> str:
        return str(self.pk)

    @property
    def kind(self) -> str:
        return "BATCH" if isinstance(self, BatchStock) else "SERIAL" if isinstance(self, SerialisedStock) else "UNKNOWN"

    def leaf(self) -> "StockUnit":
        """Return the BatchStock or SerialisedStock behind this row."""
        if type(self) is not StockUnit:
            return self
        for attr in ("batchstock", "serialisedstock"):
            try:
                return getattr(self, attr)
            except ObjectDoesNotExist:
                continue
        return self

    def age_band(self, today: date) -> str:
        return band_for_age((today - self.received_on).days)

    def _require(self, *statuses: str) -> None:
        if self.status not in statuses:
            raise Conflict(f"Stock unit {self.pk} is {self.status}; expected {' or '.join(statuses)}.")

    # Polymorphic operations, implemented by each subclass.
    def on_hand(self) -> int:
        raise NotImplementedError

    def reserved_qty(self) -> int:
        raise NotImplementedError

    def available_qty(self) -> int:
        raise NotImplementedError

    def reserve(self, qty: int) -> None:
        raise NotImplementedError

    def release(self, qty: int) -> None:
        raise NotImplementedError

    def ship(self, qty: int) -> None:
        raise NotImplementedError

    def write_off(self, qty: int) -> None:
        raise NotImplementedError

    def add(self, qty: int) -> None:
        """Put stock back: a return, a FOUND adjustment or a count surplus."""
        raise NotImplementedError

    def quarantine(self) -> None:
        self._require(StockStatus.AVAILABLE)
        if self.reserved_qty():
            raise Conflict(f"Stock unit {self.pk} has reserved stock and cannot be quarantined.")
        self.status = StockStatus.QUARANTINED

    def move_to(self, location_code: str) -> None:
        if self.on_hand() == 0:
            raise Conflict(f"Stock unit {self.pk} has nothing on hand to move.")
        self.location_code = validate_location_code(location_code)


class BatchStock(StockUnit):
    batch_no = models.CharField(max_length=50)
    qty_on_hand = models.PositiveIntegerField()
    qty_reserved = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return f"{self.sku_id} batch {self.batch_no} @ {self.location_code}"

    def on_hand(self) -> int:
        return 0 if self.status in (StockStatus.SHIPPED, StockStatus.WRITTEN_OFF) else self.qty_on_hand

    def reserved_qty(self) -> int:
        return self.qty_reserved

    def available_qty(self) -> int:
        return self.qty_on_hand - self.qty_reserved if self.status == StockStatus.AVAILABLE else 0

    def reserve(self, qty: int) -> None:
        if qty <= 0 or qty > self.available_qty():
            raise Conflict(f"Batch {self.batch_no} has only {self.available_qty()} available.")
        self.qty_reserved += qty

    def release(self, qty: int) -> None:
        if qty <= 0 or qty > self.qty_reserved:
            raise Conflict(f"Batch {self.batch_no} has only {self.qty_reserved} reserved.")
        self.qty_reserved -= qty

    def ship(self, qty: int) -> None:
        if qty <= 0 or qty > self.qty_reserved:
            raise Conflict(f"Batch {self.batch_no}: only reserved stock can be shipped.")
        self.qty_reserved -= qty
        self.qty_on_hand -= qty
        if self.qty_on_hand == 0:
            self.status = StockStatus.SHIPPED

    def write_off(self, qty: int) -> None:
        free = self.qty_on_hand - self.qty_reserved
        if qty <= 0 or qty > free:
            raise Conflict(f"Batch {self.batch_no}: can write off at most {free} (reserved stock is protected).")
        self.qty_on_hand -= qty
        if self.qty_on_hand == 0:
            self.status = StockStatus.WRITTEN_OFF

    def add(self, qty: int) -> None:
        if qty <= 0:
            raise DomainError("Quantity to add must be positive.")
        self.qty_on_hand += qty
        if self.status in (StockStatus.SHIPPED, StockStatus.WRITTEN_OFF):
            self.status = StockStatus.AVAILABLE


class SerialisedStock(StockUnit):
    serial_no = models.CharField(max_length=100, unique=True)

    def __str__(self) -> str:
        return f"{self.sku_id} serial {self.serial_no}"

    def on_hand(self) -> int:
        return 1 if self.status in (StockStatus.AVAILABLE, StockStatus.RESERVED, StockStatus.QUARANTINED) else 0

    def reserved_qty(self) -> int:
        return 1 if self.status == StockStatus.RESERVED else 0

    def available_qty(self) -> int:
        return 1 if self.status == StockStatus.AVAILABLE else 0

    @staticmethod
    def _one(qty: int) -> None:
        if qty != 1:
            raise DomainError("A serialised unit is always handled one at a time (qty must be 1).")

    def reserve(self, qty: int = 1) -> None:
        self._one(qty)
        self._require(StockStatus.AVAILABLE)
        self.status = StockStatus.RESERVED

    def release(self, qty: int = 1) -> None:
        self._one(qty)
        self._require(StockStatus.RESERVED)
        self.status = StockStatus.AVAILABLE

    def ship(self, qty: int = 1) -> None:
        self._one(qty)
        self._require(StockStatus.RESERVED)
        self.status = StockStatus.SHIPPED

    def write_off(self, qty: int = 1) -> None:
        self._one(qty)
        self._require(StockStatus.AVAILABLE, StockStatus.QUARANTINED, StockStatus.SHIPPED)
        self.status = StockStatus.WRITTEN_OFF

    def add(self, qty: int = 1) -> None:
        self._one(qty)
        self._require(StockStatus.SHIPPED, StockStatus.WRITTEN_OFF)
        self.status = StockStatus.AVAILABLE


# ---------------------------------------------------------------- reservations
class Reservation(models.Model):
    order_line_ref = models.CharField(max_length=64, unique=True)
    sku = models.ForeignKey(Sku, on_delete=models.PROTECT, related_name="reservations")
    qty = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=ReservationStatus.choices, default=ReservationStatus.RESERVED)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def release(self) -> None:
        if self.status != ReservationStatus.RESERVED:
            # BR-06: a reservation may be released only before despatch.
            raise Conflict(f"Reservation {self.order_line_ref} is {self.status} and cannot be released.")
        self.status = ReservationStatus.RELEASED

    def commit(self) -> None:
        if self.status != ReservationStatus.RESERVED:
            raise Conflict(f"Reservation {self.order_line_ref} is {self.status} and cannot be committed.")
        self.status = ReservationStatus.COMMITTED


class Allocation(models.Model):
    reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE, related_name="allocations")
    stock_unit = models.ForeignKey(StockUnit, on_delete=models.PROTECT, related_name="allocations")
    qty = models.PositiveIntegerField()


# ---------------------------------------------------------------- audit log
class MovementQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise DomainError("The stock movement log is append-only.")

    def delete(self):
        raise DomainError("The stock movement log is append-only.")


class StockMovement(models.Model):
    """Append-only audit record (FR-SA-04, FR-SA-05).

    qty_change is signed by direction: RECEIPT, RELEASE, RETURN and FOUND are
    positive; RESERVE, SHIP and losses are negative; MOVE records the quantity moved.
    """

    sku = models.ForeignKey(Sku, on_delete=models.PROTECT, related_name="movements")
    stock_unit = models.ForeignKey(StockUnit, on_delete=models.PROTECT, null=True, blank=True, related_name="movements")
    qty_change = models.IntegerField()
    type = models.CharField(max_length=12, choices=MovementType.choices)
    reason = models.CharField(max_length=16, choices=AdjustmentReason.choices, null=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    location_code = models.CharField(max_length=12, blank=True)
    note = models.CharField(max_length=255, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    objects = MovementQuerySet.as_manager()

    class Meta:
        ordering = ["-at", "-id"]
        indexes = [models.Index(fields=["type", "at"])]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise DomainError("The stock movement log is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise DomainError("The stock movement log is append-only.")


# ---------------------------------------------------------------- cycle counts
class CycleCount(models.Model):
    location_code = models.CharField(max_length=12, validators=[location_code_validator])
    status = models.CharField(max_length=10, choices=CountStatus.choices, default=CountStatus.OPEN)
    counted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cycle_counts")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="approved_counts"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)

    def submit(self) -> None:
        if self.status != CountStatus.OPEN:
            raise Conflict(f"Cycle count {self.pk} is {self.status}; only an OPEN count can be submitted.")
        missing = [line.sku.code for line in self.lines.select_related("sku") if line.counted_qty is None]
        if missing:
            raise Conflict("Record a counted quantity for every line before submitting.", uncounted=missing)
        self.status = CountStatus.SUBMITTED

    def approve(self, manager) -> None:
        if self.status != CountStatus.SUBMITTED:
            raise Conflict(f"Cycle count {self.pk} is {self.status}; submit it before approval.")
        self.status = CountStatus.APPROVED
        self.approved_by = manager
        self.approved_at = timezone.now()


class CountLine(models.Model):
    count = models.ForeignKey(CycleCount, on_delete=models.CASCADE, related_name="lines")
    sku = models.ForeignKey(Sku, on_delete=models.PROTECT)
    system_qty = models.IntegerField()
    counted_qty = models.IntegerField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["count", "sku"], name="uniq_count_line_sku")]

    def variance(self) -> int | None:
        return None if self.counted_qty is None else self.counted_qty - self.system_qty


# ---------------------------------------------------------------- suppliers
class Supplier(models.Model):
    name = models.CharField(max_length=200, unique=True)
    contact_email = models.EmailField()
    lead_time_days = models.PositiveIntegerField()
    trust_group = models.CharField(max_length=20, choices=TrustGroup.choices)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def deactivate(self) -> None:
        self.is_active = False


class SupplierSku(models.Model):
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, related_name="sku_links")
    sku = models.ForeignKey(Sku, on_delete=models.CASCADE, related_name="supplier_links")
    unit_cost = models.DecimalField(max_digits=12, decimal_places=4, validators=[MinValueValidator(0)])
    is_preferred = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["supplier", "sku"], name="uniq_supplier_sku")]


# ---------------------------------------------------------------- purchase orders
class PurchaseOrder(models.Model):
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="purchase_orders")
    status = models.CharField(max_length=20, choices=POStatus.choices, default=POStatus.DRAFT)
    created_by = models.ForeignKey(  # empty when the system suggested the order
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="created_pos"
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="approved_pos"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status"])]

    def needs_approval(self) -> bool:
        # BR-02 / FR-RR-05: orders to New untested suppliers need manager approval.
        return self.supplier.trust_group == TrustGroup.NEW_UNTESTED and self.approved_by_id is None

    def approve(self, manager) -> None:
        if self.status != POStatus.DRAFT:
            raise Conflict(f"PO {self.pk} is {self.status}; only a DRAFT can be approved.")
        self.approved_by = manager

    def send(self) -> None:
        if self.status != POStatus.DRAFT:
            raise Conflict(f"PO {self.pk} is {self.status}; only a DRAFT can be sent.")
        if self.needs_approval():
            raise Conflict(f"PO {self.pk} is to a New untested supplier and needs Inventory Manager approval first.")
        self.status = POStatus.SENT
        self.sent_at = timezone.now()

    def cancel(self) -> None:
        if self.status not in (POStatus.DRAFT, POStatus.SENT):
            raise Conflict(f"PO {self.pk} is {self.status} and cannot be cancelled.")
        self.status = POStatus.CANCELLED

    def update_receipt_status(self) -> None:
        lines = list(self.lines.all())
        if lines and all(line.outstanding() == 0 for line in lines):
            self.status = POStatus.RECEIVED
            self.received_at = timezone.now()
        elif any(line.qty_received for line in lines):
            self.status = POStatus.PARTIALLY_RECEIVED


class PurchaseOrderLine(models.Model):
    po = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="lines")
    sku = models.ForeignKey(Sku, on_delete=models.PROTECT, related_name="po_lines")
    qty_ordered = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    qty_received = models.PositiveIntegerField(default=0)

    def outstanding(self) -> int:
        return max(self.qty_ordered - self.qty_received, 0)

    def receive(self, qty: int, allow_over: bool = False) -> None:
        if qty <= 0:
            raise DomainError("Received quantity must be positive.")
        if qty > self.outstanding() and not allow_over:
            # FR-LR-03: over-receipt needs an Inventory Manager.
            raise Conflict(
                f"Receipt of {qty} exceeds the outstanding {self.outstanding()} on PO line {self.pk}. "
                "An Inventory Manager can approve it with allow_over=true.",
                outstanding=self.outstanding(),
            )
        self.qty_received += qty
