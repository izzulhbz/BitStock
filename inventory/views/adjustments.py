from ..services import AdjustmentService
from . import serializers as s
from .base import MANAGER, api, body, get_int, get_str, ok


class AdjustmentViews:
    def __init__(self, adjustments: AdjustmentService) -> None:
        self.adjustments = adjustments

    @api()
    def adjust(self, request, unit_ref: str):
        """POST /api/stock-units/<unit_ref>/adjust/ — {qty_change, reason} (FR-SA-01)."""
        data = body(request)
        unit = self.adjustments.adjust(unit_ref, get_int(data, "qty_change"), get_str(data, "reason"), request.user)
        return ok(s.unit(unit))

    @api()
    def start_count(self, request):
        """POST /api/cycle-counts/ — {location_code}."""
        count = self.adjustments.start_count(get_str(body(request), "location_code"), request.user)
        return ok(s.count(count), status=201)

    @api()
    def count_detail(self, request, count_id: int):
        return ok(s.count(self.adjustments.count(count_id)))

    @api()
    def record_count(self, request, count_id: int):
        """POST /api/cycle-counts/<id>/lines/ — {sku_code, counted_qty}."""
        data = body(request)
        self.adjustments.record(count_id, get_str(data, "sku_code"), get_int(data, "counted_qty", min_value=0))
        return ok(s.count(self.adjustments.count(count_id)))

    @api()
    def submit_count(self, request, count_id: int):
        return ok(s.count(self.adjustments.submit_count(count_id)))

    @api(MANAGER)
    def approve_count(self, request, count_id: int):
        """POST /api/cycle-counts/<id>/approve/ — posts variances as adjustments (FR-SA-03)."""
        return ok(s.count(self.adjustments.approve_count(count_id, request.user)))
