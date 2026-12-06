"""Read-only data the Orders services return or pass to their ports."""
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class QuoteLine:
    sku_code: str
    name: str
    unit_price: Decimal
    qty: int
    available: int
    supply: str  # FULL, PART or NONE (FR-OP-03)
    line_total: Decimal


@dataclass(frozen=True)
class DeliveryOption:
    method: str
    label: str
    charge: Decimal | None  # None: too heavy for this method


@dataclass(frozen=True)
class Quote:
    lines: list[QuoteLine]
    unobtainable: list[str]
    weight_g: int
    delivery_options: list[DeliveryOption]
    delivery_method: str | None
    subtotal: Decimal
    delivery_charge: Decimal
    gst: Decimal
    total: Decimal


@dataclass(frozen=True)
class OrderEvent:
    type: str  # an OrderEventType value
    order_no: str
    customer_id: str
    detail: str = ""
    at: datetime | None = None


@dataclass(frozen=True)
class Booking:
    tracking_no: str
    label_url: str


@dataclass(frozen=True)
class TrackingUpdate:
    tracking_no: str
    status: str  # a ParcelStatus value
    at: datetime


@dataclass(frozen=True)
class CourierOption:
    code: str
    name: str
    charge: Decimal
    is_default: bool = False


@dataclass(frozen=True)
class ShortShipment:
    sku_code: str
    requested: int
    shortfall: int


@dataclass
class PickResult:
    """What staff must do after a pick change: units to put back on the shelf (FR-TR-06)."""

    put_back: list[dict] = field(default_factory=list)
