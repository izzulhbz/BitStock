"""What the tools return (frozen dataclasses). The field names and types become each tool's output schema.

Only what a tool's job needs: customers' names, contact details and addresses are never included.
"""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


# ---------------------------------------------------------------- catalogue and stock
@dataclass(frozen=True)
class CatalogueItem:
    sku_code: str
    name: str
    brand: str | None
    product_type: str
    unit_price: Decimal
    specs: dict[str, str | int | float | bool | None]
    available: int

    @classmethod
    def of(cls, sku, available: int) -> "CatalogueItem":
        return cls(sku.code, sku.name, sku.brand, sku.type_slug, sku.unit_price, sku.specs, available)


@dataclass(frozen=True)
class CataloguePage:
    total_matches: int
    items: list[CatalogueItem]  # the first ones, up to the limit asked for


@dataclass(frozen=True)
class StockLevel:
    sku_code: str
    on_hand: int
    reserved: int
    available: int
    quarantined: int
    reorder_point: int

    @classmethod
    def of(cls, summary) -> "StockLevel":
        return cls(summary.sku_code, summary.on_hand, summary.reserved, summary.available, summary.quarantined,
                   summary.reorder_point)


# ---------------------------------------------------------------- restocking
@dataclass(frozen=True)
class LowStockItem:
    sku_code: str
    product: str
    available: int
    reorder_point: int
    reorder_qty: int
    on_order: int  # still to arrive on open purchase orders, drafts included


@dataclass(frozen=True)
class SupplierOption:
    supplier_id: int
    supplier: str
    unit_cost: Decimal
    lead_time_days: int
    trust_group: str
    is_preferred: bool
    recommended: bool  # the one BitStock's own supplier rule would pick

    @classmethod
    def of(cls, link, recommended: bool) -> "SupplierOption":
        supplier = link.supplier
        return cls(supplier.pk, supplier.name, link.unit_cost, supplier.lead_time_days, supplier.trust_group,
                   link.is_preferred, recommended)


@dataclass(frozen=True)
class PurchaseOrderLine:
    sku_code: str
    qty_ordered: int
    qty_received: int


@dataclass(frozen=True)
class PurchaseOrder:
    purchase_order_id: int
    supplier: str
    status: str
    needs_manager_approval: bool
    created_at: datetime
    lines: list[PurchaseOrderLine]

    @classmethod
    def of(cls, po) -> "PurchaseOrder":
        lines = [PurchaseOrderLine(line.sku.code, line.qty_ordered, line.qty_received) for line in po.lines.all()]
        return cls(po.pk, po.supplier.name, po.status, po.needs_approval(), po.created_at, lines)


# ---------------------------------------------------------------- orders
@dataclass(frozen=True)
class OrderLine:
    line_no: int
    sku_code: str
    name: str
    qty: int
    status: str


@dataclass(frozen=True)
class Parcel:
    status: str
    courier: str | None
    tracking_no: str | None


@dataclass(frozen=True)
class OrderProgress:
    order_no: str
    status: str
    placed_at: datetime
    promised_date: date | None
    is_late: bool
    lines: list[OrderLine]
    parcels: list[Parcel]

    @classmethod
    def of(cls, order, today: date) -> "OrderProgress":
        return cls(
            order.order_no, order.status, order.placed_at, order.promised_date(), order.is_late(today),
            [OrderLine(line.line_no, line.sku_code, line.sku_name, line.qty, line.status) for line in order.lines.all()],
            [Parcel(p.status, p.courier_code or None, p.tracking_no or None) for p in order.parcels.all()],
        )


@dataclass(frozen=True)
class OrderSummary:
    order_no: str
    status: str
    placed_at: datetime
    promised_date: date | None
    is_late: bool
    units: int

    @classmethod
    def of(cls, order, today: date) -> "OrderSummary":
        return cls(order.order_no, order.status, order.placed_at, order.promised_date(), order.is_late(today),
                   sum(line.qty for line in order.lines.all()))


@dataclass(frozen=True)
class OrderPage:
    total_matches: int  # stops at 200, the most the order service returns
    orders: list[OrderSummary]  # the first ones, up to the limit asked for


@dataclass(frozen=True)
class LateOrder:
    order_no: str
    status: str
    promised_date: date
    days_late: int
