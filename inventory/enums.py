"""Enumerations from the class diagram, as Django TextChoices."""
from django.db import models


class ProductCategory(models.TextChoices):
    STANDARD = "STANDARD", "Standard"
    FRAGILE = "FRAGILE", "Fragile"
    BATTERY = "BATTERY", "Battery-containing"


class SpecKind(models.TextChoices):
    """How a product type's spec field is stored and compared."""

    TEXT = "TEXT", "Text"
    NUMBER = "NUMBER", "Number"
    BOOLEAN = "BOOLEAN", "Yes or no"


class TrackingMethod(models.TextChoices):
    BATCH = "BATCH", "Batch-tracked"
    SERIAL = "SERIAL", "Serial-tracked"


class StockStatus(models.TextChoices):
    AVAILABLE = "AVAILABLE", "Available"
    RESERVED = "RESERVED", "Reserved"
    QUARANTINED = "QUARANTINED", "Quarantined"
    SHIPPED = "SHIPPED", "Shipped"
    WRITTEN_OFF = "WRITTEN_OFF", "Written off"


class MovementType(models.TextChoices):
    RECEIPT = "RECEIPT", "Receipt"
    MOVE = "MOVE", "Move"
    RESERVE = "RESERVE", "Reserve"
    RELEASE = "RELEASE", "Release"
    SHIP = "SHIP", "Ship"
    RETURN = "RETURN", "Return"
    ADJUSTMENT = "ADJUSTMENT", "Adjustment"


class AdjustmentReason(models.TextChoices):
    DAMAGED = "DAMAGED", "Damaged"
    LOST = "LOST", "Lost"
    FOUND = "FOUND", "Found"
    CORRECTION = "CORRECTION", "Correction"
    COUNT_VARIANCE = "COUNT_VARIANCE", "Cycle count variance"


MANUAL_ADJUSTMENT_REASONS = {
    AdjustmentReason.DAMAGED,
    AdjustmentReason.LOST,
    AdjustmentReason.FOUND,
    AdjustmentReason.CORRECTION,
}


class ReservationStatus(models.TextChoices):
    RESERVED = "RESERVED", "Reserved"
    RELEASED = "RELEASED", "Released"
    COMMITTED = "COMMITTED", "Committed"


class TrustGroup(models.TextChoices):
    LONG_CREDIT = "LONG_CREDIT", "Long credit period"
    QUICK_TURNAROUND = "QUICK_TURNAROUND", "Quick turnaround"
    NEW_UNTESTED = "NEW_UNTESTED", "New untested"


class POStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    SENT = "SENT", "Sent"
    PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED", "Partially received"
    RECEIVED = "RECEIVED", "Received"
    CANCELLED = "CANCELLED", "Cancelled"


OPEN_PO_STATUSES = (POStatus.DRAFT, POStatus.SENT, POStatus.PARTIALLY_RECEIVED)


class CountStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    SUBMITTED = "SUBMITTED", "Submitted"
    APPROVED = "APPROVED", "Approved"


class ShippingMode(models.TextChoices):
    AIR = "AIR", "Air"
    ROAD = "ROAD", "Road"
    SEA = "SEA", "Sea"
