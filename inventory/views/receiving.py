from datetime import date

from ..errors import DomainError, Forbidden
from ..services import ReceivingService
from . import serializers as s
from .base import api, body, get_bool, get_int, get_list, get_str, is_manager, ok


class ReceivingViews:
    def __init__(self, receiving: ReceivingService) -> None:
        self.receiving = receiving

    @api()
    def receive(self, request, po_id: int):
        """POST /api/purchase-orders/<po_id>/receive/ — {line_id, qty} receives one PO line (FR-LR-02..04).

        location_code, batch_no and serials are optional: by default the stock goes into the warehouse
        (settings.INVENTORY_WAREHOUSE_LOCATION), batches are numbered PO<id>-<date> and serial items get
        warehouse unit numbers."""
        data = body(request)
        allow_over = get_bool(data, "allow_over", False)
        if allow_over and not is_manager(request.user):
            raise Forbidden("Only an Inventory Manager can approve a receipt above the outstanding quantity.")
        received_on = get_str(data, "received_on", required=False)
        if received_on:
            try:
                received_on = date.fromisoformat(received_on)
            except ValueError:
                raise DomainError("'received_on' must be a date like 2026-12-05.", field="received_on") from None
        units = self.receiving.receive(
            po_id=po_id,
            po_line_id=get_int(data, "line_id"),
            qty=get_int(data, "qty", min_value=1),
            location_code=get_str(data, "location_code", required=False),  # default: the warehouse
            user=request.user,
            batch_no=get_str(data, "batch_no", required=False),
            serials=get_list(data, "serials", required=False),
            received_on=received_on,
            allow_over=allow_over,
        )
        return ok([s.unit(u) for u in units], status=201)

    @api()
    def move(self, request, unit_ref: str):
        """POST /api/stock-units/<unit_ref>/move/ — move a unit to another location (FR-LR-05)."""
        data = body(request)
        unit = self.receiving.move(unit_ref, get_str(data, "to_location_code"), request.user)
        return ok(s.unit(unit))
