"""Read-only data passed across the module seam (frozen dataclasses)."""
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class SkuDTO:
    code: str
    name: str
    unit_price: Decimal
    unit_weight_g: int
    category: str  # a ProductCategory value: STANDARD, FRAGILE or BATTERY


@dataclass(frozen=True)
class ReservationResult:
    ok: bool
    shortfall: int = 0


@dataclass(frozen=True)
class AllocationDTO:
    """One stock unit held for an order line: where to pick it and how many."""

    unit_ref: str
    location_code: str
    qty: int
    serial_no: str | None = None
