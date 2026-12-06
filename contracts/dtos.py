"""Read-only data passed across the module seam (frozen dataclasses)."""
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class SkuDTO:
    code: str
    name: str
    unit_price: Decimal
    unit_weight_g: int
    category: str  # a ProductCategory value: STANDARD, FRAGILE or BATTERY (decides packing and couriers)
    brand: str | None
    type_slug: str  # the product type, e.g. "graphics-cards"
    specs: dict  # the product's specs with the SKU's variant on top, e.g. {"vram_gb": 16, "length_mm": 267}
    warranty_months: int
    # what sets this SKU apart from the product's other SKUs, e.g. {"vram_gb": 16}; empty when the
    # product has one SKU. Already in specs too: this says which of those specs are the SKU's own.
    variant: dict = field(default_factory=dict)


@dataclass(frozen=True)
class CatalogueQuery:
    """What a shopper is looking for. Empty parts match everything.

    type_slug also matches every type below it (components matches graphics cards).
    specs maps a spec key to the values wanted: any value of one key, and every key, e.g.
    {"vram_gb": ["12", "16"], "ray_tracing": ["true"]}.
    """

    text: str = ""
    type_slug: str | None = None
    brand: str | None = None
    specs: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class SpecFieldDTO:
    key: str
    label: str
    kind: str  # a SpecKind value: TEXT, NUMBER or BOOLEAN
    unit: str
    filterable: bool


@dataclass(frozen=True)
class ProductTypeDTO:
    slug: str
    name: str
    parent_slug: str | None
    spec_fields: list[SpecFieldDTO]  # including the ones inherited from parent types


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
