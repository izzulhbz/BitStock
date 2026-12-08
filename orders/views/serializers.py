"""Turn Orders entities into JSON-ready dicts (JsonResponse handles Decimal, date and datetime)."""
from dataclasses import asdict, is_dataclass

from django.utils import timezone

from ..models import (
    Address,
    Customer,
    NotificationPreference,
    NotificationRecord,
    Order,
    OrderLine,
    Parcel,
    PickLine,
    PickList,
    Refund,
    ReturnLine,
    ReturnRequest,
)


def dto(value):
    if isinstance(value, list):
        return [dto(v) for v in value]
    return asdict(value) if is_dataclass(value) else value


def address(a: Address) -> dict:
    return {"id": a.pk, "line1": a.line1, "line2": a.line2, "postal_code": a.postal_code, "is_default": a.is_default}


def preferences(p: NotificationPreference) -> dict:
    return {"channels": p.channels, "events": p.events, "frequency": p.frequency}


def customer(c: Customer, detail: bool = False) -> dict:
    data = {
        "customer_id": c.customer_id,
        "name": c.name,
        "email": c.email,
        "phone": c.phone,
        "is_active": c.is_active,
        "has_login": c.user_id is not None,
        "created_at": c.created_at,
    }
    if detail:
        data["addresses"] = [address(a) for a in c.addresses.all()]
    return data


def _parcel_of(line: OrderLine) -> Parcel | None:
    item = getattr(line, "parcel_item", None)
    return item.parcel if item is not None else None


def order_line(line: OrderLine) -> dict:
    parcel = _parcel_of(line)
    return {
        "line_no": line.line_no,
        "ref": line.ref(),
        "sku_code": line.sku_code,
        "sku_name": line.sku_name,
        "category": line.category,
        "unit_price": line.unit_price,
        "unit_weight_g": line.unit_weight_g,
        "qty": line.qty,
        "line_total": line.line_total(),
        "status": line.status,
        "parcel_id": parcel.pk if parcel else None,
        "courier": parcel.courier_code if parcel else None,
        "tracking_no": parcel.tracking_no if parcel else None,
        "delivered_at": line.delivered_at,
    }


def order(o: Order, detail: bool = False) -> dict:
    payment = getattr(o, "payment", None)
    data = {
        "order_no": o.order_no,
        "customer_id": o.customer.customer_id,
        "customer_name": o.customer.name,
        "channel": o.channel,
        "status": o.status,
        "delivery_method": o.delivery_method or None,
        "ship_to": o.ship_to,
        "placed_at": o.placed_at,
        "paid_at": o.paid_at,
        "promised_date": o.promised_date(),
        "is_late": o.is_late(timezone.localdate()),
        "subtotal": o.subtotal(),
        "delivery_charge": o.delivery_charge,
        "gst": o.gst,
        "total": o.total(),
        "lines": [order_line(line) for line in o.lines.all()],
    }
    if detail:
        data["payment"] = (
            {"gateway_ref": payment.gateway_ref, "amount": payment.amount, "refunded": payment.committed_refunds(),
             "refunds": [refund(r) for r in payment.refunds.all()]}
            if payment
            else None
        )
        data["parcels"] = [parcel(p, with_order=False) for p in o.parcels.all()]
        data["returns"] = [r.return_no for r in o.returns.all()]
        data["placed_by"] = o.placed_by.username if o.placed_by else None
        data["history"] = [
            {"subject": h.subject, "from": h.from_status, "to": h.to_status, "at": h.at,
             "by": h.actor.username if h.actor else None, "note": h.note}
            for h in o.history.all()
        ]
    return data


def pick_line(p: PickLine) -> dict:
    line = p.order_line
    return {
        "id": p.pk,
        "order_no": line.order.order_no,
        "line_no": line.line_no,
        "sku_code": line.sku_code,
        "sku_name": line.sku_name,
        "location_code": p.location_code,
        "unit_ref": p.unit_ref,
        "serial_no": p.serial_no,
        "qty_to_pick": p.qty_to_pick,
        "qty_picked": p.qty_picked,
        "short_reason": p.short_reason or None,
        "put_back": p.put_back or None,
    }


def order_pick_lines(o: Order) -> list[dict]:
    """Staff only: every pick line raised for the order, in walk order (shelf location first)."""
    picks = [p for line in o.lines.all() for p in line.pick_lines.all()]
    return [pick_line(p) for p in sorted(picks, key=lambda p: (p.location_code, p.order_line.line_no, p.pk))]


def pick_list(pl: PickList) -> dict:
    return {
        "id": pl.pk,
        "created_by": pl.created_by.username,
        "created_at": pl.created_at,
        "is_done": pl.is_done,
        "lines": [pick_line(p) for p in pl.in_walk_order()],
    }


def parcel(p: Parcel, with_order: bool = True) -> dict:
    data = {
        "id": p.pk,
        "status": p.status,
        "weight_g": p.weight_g,
        "size": p.size,
        "lines": [item.order_line.line_no for item in p.items.all()],
        "handling_labels": p.handling_labels(),
        "courier": p.courier_code or None,
        "tracking_no": p.tracking_no or None,
        "label_url": p.label_url or None,
        "booking_error": p.booking_error or None,
        "despatched_at": p.despatched_at,
        "delivered_at": p.delivered_at,
    }
    if with_order:
        data["order_no"] = p.order.order_no
        data["delivery_method"] = p.order.delivery_method
    return data


def refund(r: Refund) -> dict:
    return {
        "id": r.pk,
        "amount": r.amount,
        "status": r.status,
        "reason": r.reason,
        "includes_delivery": r.includes_delivery,
        "gateway_ref": r.gateway_ref or None,
        "error": r.error or None,
        "approved_by": r.approved_by.username if r.approved_by else None,
        "issued_at": r.issued_at,
    }


def return_line(rl: ReturnLine) -> dict:
    rf = getattr(rl, "refund", None)
    return {
        "id": rl.pk,
        "line_no": rl.order_line.line_no,
        "sku_code": rl.order_line.sku_code,
        "sku_name": rl.order_line.sku_name,
        "qty": rl.qty,
        "reason": rl.reason,
        "stage": rl.stage,
        "grade": rl.grade or None,
        "outcome": rl.outcome or None,
        "unit_ref": rl.unit_ref or None,
        "serial_no": rl.serial_no or None,
        "note": rl.note,
        "refund_due": rl.refund_amount(),
        "refund": refund(rf) if rf else None,
    }


def return_request(r: ReturnRequest, detail: bool = False) -> dict:
    data = {
        "return_no": r.return_no,
        "order_no": r.order.order_no,
        "customer_id": r.order.customer.customer_id,
        "requested_at": r.requested_at,
        "is_closed": r.is_closed(),
        "lines": [return_line(rl) for rl in r.lines.all()],
    }
    if detail:
        data["history"] = [
            {"return_line": h.return_line_id, "from": h.from_status, "to": h.to_status, "at": h.at,
             "by": h.actor.username if h.actor else None, "note": h.note}
            for rl in r.lines.all()
            for h in rl.history.all()
        ]
    return data


def notification(n: NotificationRecord) -> dict:
    return {
        "id": n.pk,
        "customer_id": n.customer.customer_id,
        "event": n.event,
        "channel": n.channel,
        "order_no": n.order_no or None,
        "subject": n.subject,
        "outcome": n.outcome,
        "attempts": n.attempts,
        "error": n.error or None,
        "created_at": n.created_at,
        "sent_at": n.sent_at,
        "digest_of": n.digest_of or None,
    }
