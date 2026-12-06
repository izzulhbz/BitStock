"""Turn entities into JSON-ready dicts (JsonResponse handles Decimal, date and datetime)."""
from dataclasses import asdict, is_dataclass

from ..models import (
    CycleCount,
    Product,
    PurchaseOrder,
    Sku,
    StockMovement,
    StockUnit,
    Supplier,
    SupplierSku,
)


def dto(value):
    if isinstance(value, list):
        return [dto(v) for v in value]
    return asdict(value) if is_dataclass(value) else value


def product(p: Product, with_skus: bool = True) -> dict:
    rule = p.handling_rule()
    data = {
        "id": p.pk,
        "name": p.name,
        "description": p.description,
        "type_slug": p.product_type.slug,
        "type": p.product_type.name,
        "brand": p.brand.name if p.brand_id else None,
        "category": p.category,
        "specs": p.specs,
        "warranty_months": p.warranty_months,
        "is_active": p.is_active,
        "handling": {"pack_instructions": rule.pack_instructions(), "allowed_shipping_modes": rule.allowed_modes()},
    }
    if with_skus:
        data["skus"] = [sku(s, with_product=False) for s in p.skus.all()]
    return data


def sku(s: Sku, with_product: bool = True, with_stock: bool = False) -> dict:
    data = {
        "code": s.code,
        "variant": s.variant,
        "specs": s.specs(),
        "unit_weight_g": s.unit_weight_g,
        "unit_price": s.unit_price,
        "tracking": s.tracking,
        "reorder_point": s.reorder_point,
        "reorder_qty": s.reorder_qty,
        "is_active": s.is_active,
        "is_sellable": s.is_sellable,
    }
    if with_product:
        product = s.product
        data["product"] = {
            "id": s.product_id,
            "name": product.name,
            "type_slug": product.product_type.slug,
            "brand": product.brand.name if product.brand_id else None,
            "category": product.category,
            "warranty_months": product.warranty_months,
        }
    if with_stock:
        data["available"] = s.available_qty()
    return data


def unit(u: StockUnit) -> dict:
    data = {
        "unit_ref": u.unit_ref,
        "sku_code": u.sku.code,
        "kind": u.kind,
        "location_code": u.location_code,
        "received_on": u.received_on,
        "status": u.status,
        "on_hand": u.on_hand(),
        "reserved": u.reserved_qty(),
        "available": u.available_qty(),
    }
    if u.kind == "BATCH":
        data["batch_no"] = u.batch_no
    elif u.kind == "SERIAL":
        data["serial_no"] = u.serial_no
    return data


def movement(m: StockMovement) -> dict:
    return {
        "id": m.pk,
        "at": m.at,
        "sku_code": m.sku.code,
        "unit_ref": str(m.stock_unit_id) if m.stock_unit_id else None,
        "type": m.type,
        "qty_change": m.qty_change,
        "reason": m.reason,
        "location_code": m.location_code,
        "user": m.user.username if m.user else "system",
        "note": m.note,
    }


def count(c: CycleCount) -> dict:
    return {
        "id": c.pk,
        "location_code": c.location_code,
        "status": c.status,
        "counted_by": c.counted_by.username,
        "approved_by": c.approved_by.username if c.approved_by else None,
        "created_at": c.created_at,
        "approved_at": c.approved_at,
        "lines": [
            {
                "sku_code": line.sku.code,
                "system_qty": line.system_qty,
                "counted_qty": line.counted_qty,
                "variance": line.variance(),
            }
            for line in c.lines.select_related("sku").order_by("sku__code")
        ],
    }


def supplier(s: Supplier, with_skus: bool = False) -> dict:
    data = {
        "id": s.pk,
        "name": s.name,
        "contact_email": s.contact_email,
        "lead_time_days": s.lead_time_days,
        "trust_group": s.trust_group,
        "is_active": s.is_active,
    }
    if with_skus:
        data["skus"] = [supplier_sku(link) for link in s.sku_links.select_related("sku__product").order_by("sku__code")]
    return data


def supplier_sku(link: SupplierSku) -> dict:
    return {
        "supplier_id": link.supplier_id,
        "sku_code": link.sku.code,
        "product": link.sku.product.name,
        "unit_cost": link.unit_cost,
        "is_preferred": link.is_preferred,
    }


def supplier_option(link: SupplierSku, recommended: bool = False) -> dict:
    return {
        "supplier": supplier(link.supplier),
        "sku_code": link.sku.code,
        "unit_cost": link.unit_cost,
        "is_preferred": link.is_preferred,
        "recommended": recommended,
    }


def purchase_order(po: PurchaseOrder) -> dict:
    return {
        "id": po.pk,
        "supplier": {"id": po.supplier_id, "name": po.supplier.name, "trust_group": po.supplier.trust_group,
                     "lead_time_days": po.supplier.lead_time_days},
        "status": po.status,
        "needs_approval": po.needs_approval(),
        "created_by": po.created_by.username if po.created_by else "system",
        "approved_by": po.approved_by.username if po.approved_by else None,
        "created_at": po.created_at,
        "sent_at": po.sent_at,
        "received_at": po.received_at,
        "lines": [
            {
                "line_id": line.pk,
                "sku_code": line.sku.code,
                "product": line.sku.product.name,
                "tracking": line.sku.tracking,
                "qty_ordered": line.qty_ordered,
                "qty_received": line.qty_received,
                "outstanding": line.outstanding(),
            }
            for line in po.lines.select_related("sku__product").order_by("pk")
        ],
    }
