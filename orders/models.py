"""Entities from the Orders class diagram.

Fields with rules attached (statuses, stages, refund amounts) change only
through entity methods. Orders keeps copies of SKU data (name, price, weight,
category) taken when the order is placed and never reads Inventory's tables.
"""
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Sum
from django.utils import timezone

from common.errors import Conflict, DomainError

from . import pricing
from .enums import (
    CLOSED_ORDER_STATUSES,
    DEAD_LINE_STATUSES,
    SHIPPED_LINE_STATUSES,
    Channel,
    DeliveryMethod,
    Frequency,
    Grade,
    LineStatus,
    NotificationOutcome,
    OPTIONAL_EVENTS,
    OrderChannel,
    OrderEventType,
    OrderStatus,
    ParcelSize,
    ParcelStatus,
    PutBack,
    RefundStatus,
    ReturnReason,
    ReturnStage,
    SHOP_FAULT_REASONS,
    UnfitOutcome,
)

USER = settings.AUTH_USER_MODEL
ORDER_NO_BASE = 100000
postal_code_validator = RegexValidator(r"^\d{6}$", "A Singapore postal code has 6 digits.")


def _number_from(text: str, prefix: str, base: int = 0) -> int | None:
    text = (text or "").strip().upper()
    if prefix and text.startswith(prefix):
        text = text[len(prefix):]
    return int(text) - base if text.isdigit() and int(text) > base else None


# ---------------------------------------------------------------- customers
class Customer(models.Model):
    user = models.OneToOneField(USER, on_delete=models.PROTECT, null=True, blank=True, related_name="customer")
    name = models.CharField(max_length=120)
    email = models.EmailField(null=True, blank=True, unique=True)
    phone = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(USER, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["phone"])]

    def __str__(self) -> str:
        return f"{self.customer_id} {self.name}"

    @property
    def customer_id(self) -> str:
        return f"C{self.pk:05d}"

    @staticmethod
    def pk_from(customer_id: str) -> int | None:
        return _number_from(customer_id, "C")

    def default_address(self) -> "Address | None":
        return self.addresses.filter(is_default=True).first() or self.addresses.first()

    def require_active(self) -> None:
        if not self.is_active:
            raise Conflict(f"Customer {self.customer_id} is closed and cannot place orders.")  # BR-01

    def close(self) -> None:
        if not self.is_active:
            raise Conflict(f"Customer {self.customer_id} is already closed.")
        self.is_active = False


class Address(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="addresses")
    line1 = models.CharField(max_length=200)
    line2 = models.CharField(max_length=200, blank=True)
    postal_code = models.CharField(max_length=6, validators=[postal_code_validator])
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ["-is_default", "id"]

    def as_text(self) -> str:
        parts = [self.line1, self.line2, f"Singapore {self.postal_code}"]
        return ", ".join(p for p in parts if p)


def _default_channels() -> list[str]:
    return [Channel.EMAIL.value]


def _default_events() -> list[str]:
    return list(OPTIONAL_EVENTS)


class NotificationPreference(models.Model):
    customer = models.OneToOneField(Customer, on_delete=models.CASCADE, related_name="preferences")
    channels = models.JSONField(default=_default_channels, blank=True)  # list of Channel values; empty = none
    events = models.JSONField(default=_default_events, blank=True)  # list of OrderEventType values
    frequency = models.CharField(max_length=12, choices=Frequency.choices, default=Frequency.INSTANT)

    def wants(self, event_type: str) -> bool:
        return event_type in self.events

    def update(self, channels=None, events=None, frequency=None) -> None:
        if channels is not None:
            bad = set(channels) - set(Channel.values)
            if bad:
                raise DomainError(f"Unknown channels {sorted(bad)}. Use {Channel.values}.", field="channels")
            self.channels = sorted(set(channels))
        if events is not None:
            bad = set(events) - set(OPTIONAL_EVENTS)
            if bad:
                raise DomainError(f"Unknown events {sorted(bad)}. Use {list(OPTIONAL_EVENTS)}.", field="events")
            self.events = sorted(set(events))
        if frequency is not None:
            if frequency not in Frequency.values:
                raise DomainError(f"frequency must be one of {Frequency.values}.", field="frequency")
            self.frequency = frequency


DIGEST = "DIGEST"


class NotificationRecord(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="notifications")
    event = models.CharField(max_length=20, choices=[*OrderEventType.choices, (DIGEST, "Daily digest")])
    channel = models.CharField(max_length=5, choices=Channel.choices)
    order_no = models.CharField(max_length=20, blank=True)
    subject = models.CharField(max_length=200)
    body = models.TextField()
    outcome = models.CharField(max_length=8, choices=NotificationOutcome.choices)
    attempts = models.PositiveSmallIntegerField(default=0)
    error = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    digest_of = models.PositiveIntegerField(default=0)  # >0 for a digest message: how many events it covers

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["outcome", "created_at"])]


# ---------------------------------------------------------------- basket
class Basket(models.Model):
    customer = models.OneToOneField(Customer, on_delete=models.CASCADE, related_name="basket")
    updated_at = models.DateTimeField(auto_now=True)


class BasketLine(models.Model):
    basket = models.ForeignKey(Basket, on_delete=models.CASCADE, related_name="lines")
    sku_code = models.CharField(max_length=50)
    qty = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["basket", "sku_code"], name="one_line_per_sku")]


class DeliveryRate(models.Model):
    """Charge for a delivery method up to a total parcel weight (one row per weight band)."""

    method = models.CharField(max_length=10, choices=DeliveryMethod.choices)
    max_weight_g = models.PositiveIntegerField()
    charge = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])

    class Meta:
        ordering = ["method", "max_weight_g"]
        constraints = [models.UniqueConstraint(fields=["method", "max_weight_g"], name="one_rate_per_band")]


# ---------------------------------------------------------------- orders
class Order(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="orders")
    channel = models.CharField(max_length=8, choices=OrderChannel.choices)
    status = models.CharField(max_length=18, choices=OrderStatus.choices, default=OrderStatus.PENDING_PAYMENT)
    delivery_method = models.CharField(max_length=10, choices=DeliveryMethod.choices, blank=True)  # blank = collected in store
    ship_to = models.CharField(max_length=300, blank=True)
    delivery_charge = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    gst = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    placed_by = models.ForeignKey(USER, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    placed_at = models.DateTimeField(default=timezone.now)
    paid_at = models.DateTimeField(null=True, blank=True)
    late_flagged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-placed_at", "-id"]
        indexes = [models.Index(fields=["status", "placed_at"])]

    def __str__(self) -> str:
        return f"Order {self.order_no}"

    @property
    def order_no(self) -> str:
        return str(ORDER_NO_BASE + self.pk)

    @staticmethod
    def pk_from(order_no: str) -> int | None:
        return _number_from(order_no, "ORD-", ORDER_NO_BASE)

    def subtotal(self) -> Decimal:
        return sum((line.line_total() for line in self.lines.all()), Decimal("0.00"))

    def total(self) -> Decimal:
        return self.subtotal() + self.delivery_charge + self.gst

    def promised_date(self) -> date | None:
        return pricing.promised_date(self.delivery_method, self.paid_at or self.placed_at)

    def is_late(self, today: date) -> bool:
        promised = self.promised_date()
        return bool(promised) and self.status not in CLOSED_ORDER_STATUSES and today > promised

    def active_lines(self) -> list["OrderLine"]:
        return [line for line in self.lines.all() if line.status not in DEAD_LINE_STATUSES]

    def derived_status(self) -> str:
        """FR-FL-08, FR-SH-06: the order's status follows its lines."""
        if self.status == OrderStatus.PENDING_PAYMENT:
            return self.status
        active = self.active_lines()
        if not active:
            return OrderStatus.CANCELLED
        statuses = {line.status for line in active}
        if statuses == {LineStatus.DELIVERED}:
            return OrderStatus.DELIVERED
        if statuses <= set(SHIPPED_LINE_STATUSES):
            return OrderStatus.DESPATCHED
        if statuses & set(SHIPPED_LINE_STATUSES):
            return OrderStatus.PARTLY_DESPATCHED
        if statuses == {LineStatus.PACKED}:
            return OrderStatus.PACKED
        if statuses & {LineStatus.PICKED, LineStatus.PACKED} or self.status == OrderStatus.PICKING:
            return OrderStatus.PICKING
        return OrderStatus.PAID


class OrderLine(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines")
    line_no = models.PositiveSmallIntegerField()
    sku_code = models.CharField(max_length=50)
    sku_name = models.CharField(max_length=200)
    category = models.CharField(max_length=20)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)  # FR-OP-09: price when ordered
    unit_weight_g = models.PositiveIntegerField()
    qty = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    status = models.CharField(max_length=12, choices=LineStatus.choices, default=LineStatus.RESERVED)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["order_id", "line_no"]
        constraints = [models.UniqueConstraint(fields=["order", "line_no"], name="unique_line_no")]
        indexes = [models.Index(fields=["sku_code", "status"])]

    def __str__(self) -> str:
        return self.ref()

    def ref(self) -> str:
        """The reference Inventory knows this line by."""
        return f"ORD-{self.order.order_no}-{self.line_no}"

    def line_total(self) -> Decimal:
        return self.unit_price * self.qty

    def paid_amount(self) -> Decimal:
        return pricing.with_gst(self.line_total())

    def weight_g(self) -> int:
        return self.unit_weight_g * self.qty

    def has_reservation(self) -> bool:
        return self.status in (LineStatus.RESERVED, LineStatus.PICKED, LineStatus.PACKED)

    def can_cancel(self) -> bool:
        return self.status not in SHIPPED_LINE_STATUSES and self.status not in DEAD_LINE_STATUSES

    def cancel(self, to: str = LineStatus.CANCELLED) -> None:
        if self.status in SHIPPED_LINE_STATUSES:
            raise Conflict(f"Line {self.line_no} has been despatched; request a return instead.", line_no=self.line_no)  # BR-03
        if self.status in DEAD_LINE_STATUSES:
            raise Conflict(f"Line {self.line_no} is already {self.status}.", line_no=self.line_no)
        self.status = to

    def delivery_share(self) -> Decimal:
        """This line's share of the delivery charge including GST, by value."""
        order = self.order
        subtotal = order.subtotal()
        if not order.delivery_charge or not subtotal:
            return Decimal("0.00")
        return pricing.money(pricing.with_gst(order.delivery_charge) * self.line_total() / subtotal)


class Payment(models.Model):
    order = models.OneToOneField(Order, on_delete=models.PROTECT, related_name="payment")
    gateway_ref = models.CharField(max_length=64)  # never a card number (NFR-SE-03)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    paid_at = models.DateTimeField(default=timezone.now)

    def committed_refunds(self) -> Decimal:
        total = self.refunds.exclude(status=RefundStatus.FAILED).aggregate(s=Sum("amount"))["s"]
        return total or Decimal("0.00")

    def refundable(self) -> Decimal:
        return self.amount - self.committed_refunds()


class HistoryQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise DomainError("Status history is append-only.")

    def delete(self):
        raise DomainError("Status history is append-only.")


class StatusChange(models.Model):
    """Append-only history of order, line and return-line statuses (FR-TR-07, FR-RR-11, NFR-SA-05)."""

    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="history")
    return_line = models.ForeignKey("ReturnLine", on_delete=models.PROTECT, null=True, blank=True, related_name="history")
    subject = models.CharField(max_length=40)  # "order", "line 2", "return line 7"
    from_status = models.CharField(max_length=20, blank=True)
    to_status = models.CharField(max_length=20)
    actor = models.ForeignKey(USER, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    note = models.CharField(max_length=255, blank=True)
    at = models.DateTimeField(auto_now_add=True)

    objects = HistoryQuerySet.as_manager()

    class Meta:
        ordering = ["at", "id"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise DomainError("Status history is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise DomainError("Status history is append-only.")


# ---------------------------------------------------------------- pick and pack
class PickList(models.Model):
    created_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    is_done = models.BooleanField(default=False)

    def in_walk_order(self) -> list["PickLine"]:
        return sorted(self.lines.all(), key=lambda p: (p.location_code, p.order_line.order_id, p.order_line.line_no))

    def refresh_done(self) -> None:
        self.is_done = all(p.is_settled() for p in self.lines.all())


class PickLine(models.Model):
    pick_list = models.ForeignKey(PickList, on_delete=models.CASCADE, related_name="lines")
    order_line = models.ForeignKey(OrderLine, on_delete=models.PROTECT, related_name="pick_lines")
    unit_ref = models.CharField(max_length=20)
    location_code = models.CharField(max_length=12)
    serial_no = models.CharField(max_length=100, null=True, blank=True)
    qty_to_pick = models.PositiveIntegerField()
    qty_picked = models.PositiveIntegerField(default=0)
    short_reason = models.CharField(max_length=200, blank=True)
    put_back = models.CharField(max_length=8, choices=PutBack.choices, default=PutBack.NONE, blank=True)

    class Meta:
        ordering = ["location_code", "id"]

    def is_picked(self) -> bool:
        return self.qty_picked == self.qty_to_pick

    def is_settled(self) -> bool:
        return self.is_picked() or bool(self.short_reason) or self.order_line.status in DEAD_LINE_STATUSES

    def confirm(self, qty: int, serial_no: str | None) -> None:
        if self.is_picked():
            raise Conflict(f"Pick line {self.pk} is already picked.")
        if self.short_reason:
            raise Conflict(f"Pick line {self.pk} was reported short.")
        if self.serial_no and serial_no != self.serial_no:
            raise Conflict(f"Serial {serial_no} is not allocated to order line {self.order_line.ref()}.", field="serial_no")  # FR-FL-04
        if qty != self.qty_to_pick:
            raise DomainError(
                f"Pick exactly {self.qty_to_pick}, or report the line short.", field="qty", qty_to_pick=self.qty_to_pick
            )
        self.qty_picked = qty


class Parcel(models.Model):
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="parcels")
    weight_g = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    size = models.CharField(max_length=1, choices=ParcelSize.choices)
    status = models.CharField(max_length=16, choices=ParcelStatus.choices, default=ParcelStatus.PACKED)
    courier_code = models.CharField(max_length=20, blank=True)
    tracking_no = models.CharField(max_length=40, blank=True, db_index=True)
    label_url = models.URLField(blank=True)
    booking_error = models.CharField(max_length=255, blank=True)
    packed_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    packed_at = models.DateTimeField(auto_now_add=True)
    despatched_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["id"]

    def categories(self) -> set[str]:
        return {item.order_line.category for item in self.items.all()}

    def handling_labels(self) -> list[str]:
        """FR-FL-07: labels from each SKU's handling category."""
        labels = {"FRAGILE": "Fragile", "BATTERY": "Lithium battery (UN3481)"}
        return sorted(labels[c] for c in self.categories() if c in labels)

    def book(self, courier_code: str, tracking_no: str, label_url: str) -> None:
        if self.status != ParcelStatus.PACKED:
            raise Conflict(f"Parcel {self.pk} is {self.status}; only a packed parcel can be booked.")
        self.courier_code, self.tracking_no, self.label_url = courier_code, tracking_no, label_url
        self.booking_error = ""
        self.status = ParcelStatus.BOOKED

    def collect(self) -> None:
        if self.status != ParcelStatus.BOOKED:
            raise Conflict(f"Parcel {self.pk} is {self.status}; book it with a courier first.")
        self.status = ParcelStatus.DESPATCHED
        self.despatched_at = timezone.now()

    def apply(self, status: str, at) -> None:
        if self.status in (ParcelStatus.PACKED, ParcelStatus.BOOKED):
            raise Conflict(f"Parcel {self.pk} has not been collected yet.")
        if self.status == ParcelStatus.DELIVERED:
            raise Conflict(f"Parcel {self.pk} is already delivered.")
        self.status = status
        if status == ParcelStatus.DELIVERED:
            self.delivered_at = at


class ParcelItem(models.Model):
    parcel = models.ForeignKey(Parcel, on_delete=models.CASCADE, related_name="items")
    order_line = models.OneToOneField(OrderLine, on_delete=models.PROTECT, related_name="parcel_item")
    qty = models.PositiveIntegerField()


# ---------------------------------------------------------------- returns
class ReturnRequest(models.Model):
    order = models.ForeignKey(Order, on_delete=models.PROTECT, related_name="returns")
    requested_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-requested_at", "-id"]

    @property
    def return_no(self) -> str:
        return f"RMA-{self.pk:05d}"

    @staticmethod
    def pk_from(return_no: str) -> int | None:
        return _number_from(return_no, "RMA-")

    @staticmethod
    def within_window(delivered_on: date, today: date) -> bool:
        return (today - delivered_on).days <= settings.ORDERS_RETURN_WINDOW_DAYS  # BR-05

    def is_closed(self) -> bool:
        return all(line.stage == ReturnStage.CLOSED for line in self.lines.all())


# Allowed next stage for each stage (FR-RR-10). Unfit units go from INSPECTION to REFUND then CLOSED.
NEXT_STAGE = {
    ReturnStage.REQUESTED: ReturnStage.RECEIVED,
    ReturnStage.RECEIVED: ReturnStage.INSPECTION,
    ReturnStage.INSPECTION: ReturnStage.REFUND,
    ReturnStage.REFUND: ReturnStage.REPACKAGING,
    ReturnStage.REPACKAGING: ReturnStage.RETURNED_TO_STOCK,
    ReturnStage.RETURNED_TO_STOCK: ReturnStage.CLOSED,
}


class ReturnLine(models.Model):
    request = models.ForeignKey(ReturnRequest, on_delete=models.CASCADE, related_name="lines")
    order_line = models.ForeignKey(OrderLine, on_delete=models.PROTECT, related_name="return_lines")
    qty = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    reason = models.CharField(max_length=20, choices=ReturnReason.choices)
    stage = models.CharField(max_length=18, choices=ReturnStage.choices, default=ReturnStage.REQUESTED)
    grade = models.CharField(max_length=18, choices=Grade.choices, blank=True)
    outcome = models.CharField(max_length=8, choices=UnfitOutcome.choices, blank=True)
    unit_ref = models.CharField(max_length=20, blank=True)
    serial_no = models.CharField(max_length=100, blank=True)
    note = models.CharField(max_length=255, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["stage"])]

    def advance(self, to: str) -> str:
        """Move to the next stage; refuse to skip one. Returns the previous stage."""
        allowed = NEXT_STAGE.get(self.stage)
        if self.stage == ReturnStage.REFUND and self.grade == Grade.UNFIT:
            allowed = ReturnStage.CLOSED
        if to != allowed:
            raise Conflict(
                f"Return line {self.pk} is at {self.stage}; the next stage is {allowed or 'none'}, not {to}.",
                stage=self.stage,
            )
        before, self.stage = self.stage, to
        return before

    def require_stage(self, stage: str) -> None:
        if self.stage != stage:
            raise Conflict(f"Return line {self.pk} is at {self.stage}, not {stage}.", stage=self.stage)

    def refund_amount(self) -> Decimal:
        """Value paid for the returned quantity, plus its delivery share when the shop was at fault (BR-07)."""
        line = self.order_line
        amount = pricing.with_gst(line.unit_price * self.qty)
        if self.reason in SHOP_FAULT_REASONS:
            amount += pricing.money(line.delivery_share() * self.qty / line.qty)
        return amount


class Refund(models.Model):
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    order_line = models.ForeignKey(OrderLine, on_delete=models.PROTECT, null=True, blank=True, related_name="refunds")
    return_line = models.OneToOneField(ReturnLine, on_delete=models.PROTECT, null=True, blank=True, related_name="refund")
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    includes_delivery = models.BooleanField(default=False)
    reason = models.CharField(max_length=120)
    status = models.CharField(max_length=16, choices=RefundStatus.choices)
    gateway_ref = models.CharField(max_length=64, blank=True)
    error = models.CharField(max_length=255, blank=True)
    approved_by = models.ForeignKey(USER, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    issued_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    @staticmethod
    def needs_approval(amount: Decimal, limit: Decimal) -> bool:
        return amount > limit  # BR-06

    def approve(self, manager) -> None:
        if self.status != RefundStatus.PENDING_APPROVAL:
            raise Conflict(f"Refund {self.pk} is {self.status}; only a pending refund can be approved.")
        self.approved_by = manager

    def mark_issued(self, gateway_ref: str) -> None:
        self.status, self.gateway_ref, self.error = RefundStatus.ISSUED, gateway_ref, ""
        self.issued_at = timezone.now()
