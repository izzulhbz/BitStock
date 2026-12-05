from ..services import StockService
from . import serializers as s
from .base import api, body, get_str, ok, query_int


class StockViews:
    def __init__(self, stock: StockService) -> None:
        self.stock = stock

    @api()
    def sku_stock(self, request, code: str):
        """GET /api/skus/<code>/stock/ — available, reserved and total, plus each unit (FR-ST-05)."""
        return ok(
            {
                "summary": s.dto(self.stock.summary(code)),
                "units": [s.unit(u) for u in self.stock.units_for(code)],
            }
        )

    @api()
    def history(self, request, code: str):
        """GET /api/skus/<code>/movements/?limit= — the audit log for one SKU (FR-SA-04)."""
        limit = query_int(request, "limit", 200)
        return ok([s.movement(m) for m in self.stock.history(code, limit)])

    @api()
    def quarantine(self, request, unit_ref: str):
        data = body(request)
        unit = self.stock.quarantine(unit_ref, get_str(data, "reason"), request.user)
        return ok(s.unit(unit))
