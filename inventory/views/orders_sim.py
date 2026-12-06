"""Stand-in for the Orders module (Module 1), so the contracts can be tried from Postman.

Each endpoint calls exactly one contract method, the same call Orders will make.
"""
from contracts import ProductCatalogue, StockReservation, StockReturn

from ..events import RecentEventsListener
from . import serializers as s
from .base import api, body, catalogue_query, get_int, get_str, ok


class OrdersSimViews:
    def __init__(
        self,
        catalogue: ProductCatalogue,
        reservation: StockReservation,
        returns: StockReturn,
        listener: RecentEventsListener,
    ) -> None:
        self.catalogue = catalogue
        self.reservation = reservation
        self.returns = returns
        self.listener = listener

    @api()
    def search(self, request):
        return ok(s.dto(self.catalogue.search(catalogue_query(request))))

    @api()
    def get_sku(self, request, code: str):
        return ok(s.dto(self.catalogue.get_sku(code)))

    @api()
    def available(self, request, code: str):
        return ok({"sku_code": code, "available": self.reservation.available(code)})

    @api()
    def reserve(self, request):
        data = body(request)
        result = self.reservation.reserve(
            get_str(data, "order_line_ref"), get_str(data, "sku_code"), get_int(data, "qty", min_value=1)
        )
        return ok(s.dto(result), status=201 if result.ok else 409)

    @api()
    def release(self, request, ref: str):
        self.reservation.release(ref)
        return ok({"order_line_ref": ref, "status": "RELEASED"})

    @api()
    def commit(self, request, ref: str):
        self.reservation.commit(ref)
        return ok({"order_line_ref": ref, "status": "COMMITTED"})

    @api()
    def allocations(self, request, ref: str):
        return ok(s.dto(self.reservation.allocations(ref)))

    @api()
    def restock(self, request, unit_ref: str):
        data = body(request)
        unit = self.returns.restock(
            unit_ref, get_str(data, "location_code"), get_int(data, "qty", required=False, default=1, min_value=1)
        )
        return ok(s.unit(unit))

    @api()
    def write_off(self, request, unit_ref: str):
        data = body(request)
        unit = self.returns.write_off(
            unit_ref, get_str(data, "reason"), get_int(data, "qty", required=False, default=1, min_value=1)
        )
        return ok(s.unit(unit))

    @api()
    def events(self, request):
        """GET /api/orders-sim/events/ — what the Orders module would have been told (FR-SR-07)."""
        return ok(self.listener.recent())
