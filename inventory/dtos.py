"""Read-only results returned by Inventory's own services (frozen dataclasses)."""
from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class LocationQty:
    location_code: str
    on_hand: int


@dataclass(frozen=True)
class StockSummary:
    sku_code: str
    on_hand: int
    reserved: int
    available: int
    quarantined: int
    reorder_point: int
    locations: list[LocationQty] = field(default_factory=list)


@dataclass(frozen=True)
class StockLevel:
    sku_code: str
    product: str
    on_hand: int
    reserved: int
    available: int
    reorder_point: int
    low_stock: bool


@dataclass(frozen=True)
class DashboardData:
    total_skus: int
    total_units_on_hand: int
    low_stock: list[StockLevel]
    stock_levels: list[StockLevel]
    open_purchase_orders: list[dict]


@dataclass(frozen=True)
class SlowMovingRow:
    sku_code: str
    on_hand: int
    last_outbound: date | None
    days_since: int


@dataclass(frozen=True)
class AgeingRow:
    sku_code: str
    unit_ref: str
    kind: str
    batch_or_serial: str
    location_code: str
    qty: int
    received_on: date
    age_days: int
    band: str


@dataclass(frozen=True)
class LeadTimeRow:
    po_id: int
    supplier: str
    promised_days: int
    actual_days: int
    late_by_days: int
