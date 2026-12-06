"""Enumerations from the Orders class diagram, as Django TextChoices."""
from django.db import models


class OrderChannel(models.TextChoices):
    ONLINE = "ONLINE", "Online"
    IN_STORE = "IN_STORE", "In-store"


class OrderStatus(models.TextChoices):
    PENDING_PAYMENT = "PENDING_PAYMENT", "Pending payment"
    PAID = "PAID", "Paid"
    PICKING = "PICKING", "Picking"
    PACKED = "PACKED", "Packed"
    PARTLY_DESPATCHED = "PARTLY_DESPATCHED", "Partly despatched"
    DESPATCHED = "DESPATCHED", "Despatched"
    DELIVERED = "DELIVERED", "Delivered"
    CANCELLED = "CANCELLED", "Cancelled"


CLOSED_ORDER_STATUSES = (OrderStatus.DELIVERED, OrderStatus.CANCELLED)


class LineStatus(models.TextChoices):
    RESERVED = "RESERVED", "Reserved"
    BACK_ORDERED = "BACK_ORDERED", "Back-ordered"
    PICKED = "PICKED", "Picked"
    PACKED = "PACKED", "Packed"
    DESPATCHED = "DESPATCHED", "Despatched"
    DELIVERED = "DELIVERED", "Delivered"
    CANCELLED = "CANCELLED", "Cancelled"
    UNOBTAINABLE = "UNOBTAINABLE", "Unobtainable"


DEAD_LINE_STATUSES = (LineStatus.CANCELLED, LineStatus.UNOBTAINABLE)
SHIPPED_LINE_STATUSES = (LineStatus.DESPATCHED, LineStatus.DELIVERED)


class DeliveryMethod(models.TextChoices):
    NEXT_DAY = "NEXT_DAY", "Next day"
    THREE_DAY = "THREE_DAY", "Three day"
    ONE_WEEK = "ONE_WEEK", "One week"


class ParcelSize(models.TextChoices):
    SMALL = "S", "Small"
    MEDIUM = "M", "Medium"
    LARGE = "L", "Large"


class ParcelStatus(models.TextChoices):
    PACKED = "PACKED", "Packed"
    BOOKED = "BOOKED", "Booked"
    DESPATCHED = "DESPATCHED", "Despatched"
    IN_TRANSIT = "IN_TRANSIT", "In transit"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY", "Out for delivery"
    DELIVERED = "DELIVERED", "Delivered"
    FAILED = "FAILED", "Failed delivery"


TRACKING_STATUSES = (ParcelStatus.IN_TRANSIT, ParcelStatus.OUT_FOR_DELIVERY, ParcelStatus.DELIVERED, ParcelStatus.FAILED)


class PutBack(models.TextChoices):
    NONE = "", "None"
    PENDING = "PENDING", "Put back pending"
    DONE = "DONE", "Put back"


class ReturnReason(models.TextChoices):
    FAULTY = "FAULTY", "Faulty"
    DAMAGED_IN_TRANSIT = "DAMAGED_IN_TRANSIT", "Damaged in transit"
    WRONG_ITEM = "WRONG_ITEM", "Wrong item"
    CHANGED_MIND = "CHANGED_MIND", "Changed mind"


SHOP_FAULT_REASONS = (ReturnReason.FAULTY, ReturnReason.DAMAGED_IN_TRANSIT, ReturnReason.WRONG_ITEM)


class ReturnStage(models.TextChoices):
    REQUESTED = "REQUESTED", "Requested"
    RECEIVED = "RECEIVED", "Received"
    INSPECTION = "INSPECTION", "Inspection"
    REFUND = "REFUND", "Refund"
    REPACKAGING = "REPACKAGING", "Repackaging"
    RETURNED_TO_STOCK = "RETURNED_TO_STOCK", "Returned to stock"
    CLOSED = "CLOSED", "Closed"


class Grade(models.TextChoices):
    RESELLABLE = "RESELLABLE", "Resellable"
    NEEDS_REPACKAGING = "NEEDS_REPACKAGING", "Needs repackaging"
    UNFIT = "UNFIT", "Unfit for sale"


class UnfitOutcome(models.TextChoices):
    DISCARD = "DISCARD", "Discard"
    REPRICE = "REPRICE", "Reprice as open-box"


class RefundStatus(models.TextChoices):
    PENDING = "PENDING", "Being issued"
    PENDING_APPROVAL = "PENDING_APPROVAL", "Pending approval"
    ISSUED = "ISSUED", "Issued"
    FAILED = "FAILED", "Failed"


class Channel(models.TextChoices):
    EMAIL = "EMAIL", "Email"
    SMS = "SMS", "SMS"


class Frequency(models.TextChoices):
    INSTANT = "INSTANT", "Instant"
    DAILY_DIGEST = "DAILY_DIGEST", "Daily digest"


class OrderEventType(models.TextChoices):
    CONFIRMED = "CONFIRMED", "Order confirmed"
    DESPATCHED = "DESPATCHED", "Despatched"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY", "Out for delivery"
    DELIVERED = "DELIVERED", "Delivered"
    DELAYED = "DELAYED", "Delayed"
    CANCELLED = "CANCELLED", "Cancelled"
    BACK_ORDER_RESERVED = "BACK_ORDER_RESERVED", "Back-order reserved"
    RETURN_UPDATE = "RETURN_UPDATE", "Return update"
    REFUND_ISSUED = "REFUND_ISSUED", "Refund issued"


# Receipts go by email whatever the customer's preferences (FR-NT-04).
RECEIPT_EVENTS = (OrderEventType.CONFIRMED, OrderEventType.REFUND_ISSUED)
# Events a customer can switch on or off (FR-NT-02).
OPTIONAL_EVENTS = tuple(e for e in OrderEventType.values if e not in RECEIPT_EVENTS)


class NotificationOutcome(models.TextChoices):
    QUEUED = "QUEUED", "Queued for digest"
    SENT = "SENT", "Sent"
    FAILED = "FAILED", "Failed"
    SKIPPED = "SKIPPED", "Skipped (no contact detail)"
