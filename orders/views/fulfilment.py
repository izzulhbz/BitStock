"""F4 Pick and pack, and F5 shipping."""
from django.utils import timezone

from ..dtos import TrackingUpdate
from ..services import FulfilmentService, ShippingService
from . import serializers as s
from .base import OPS, WAREHOUSE, api, body, get_bool, get_int, get_list, get_str, ok


class FulfilmentViews:
    def __init__(self, fulfilment: FulfilmentService) -> None:
        self.fulfilment = fulfilment

    @api(*WAREHOUSE)
    def pick_queue(self, request):
        return ok([s.order(o) for o in self.fulfilment.pick_queue()])

    @api(*WAREHOUSE)
    def create_pick_list(self, request):
        order_nos = [str(n) for n in get_list(body(request), "order_nos")]
        return ok(s.pick_list(self.fulfilment.create_pick_list(order_nos, request.user)), status=201)

    @api(*WAREHOUSE)
    def pick_list(self, request, pick_list_id: int):
        return ok(s.pick_list(self.fulfilment.get_pick_list(pick_list_id)))

    @api(*WAREHOUSE)
    def confirm_pick(self, request, pick_line_id: int):
        data = body(request)
        pick = self.fulfilment.confirm_pick(
            pick_line_id, get_int(data, "qty", min_value=1), get_str(data, "serial_no", required=False), request.user
        )
        return ok(s.pick_line(pick))

    @api(*WAREHOUSE)
    def report_short(self, request, pick_line_id: int):
        return ok(self.fulfilment.report_short(pick_line_id, get_str(body(request), "reason"), request.user))

    @api(*WAREHOUSE)
    def put_backs(self, request):
        return ok([s.pick_line(p) for p in self.fulfilment.put_backs()])

    @api(*WAREHOUSE)
    def confirm_put_back(self, request, pick_line_id: int):
        return ok(s.pick_line(self.fulfilment.confirm_put_back(pick_line_id)))

    @api(*WAREHOUSE)
    def pack(self, request, order_no: str):
        data = body(request)
        line_nos = get_list(data, "line_nos")
        parcel = self.fulfilment.pack(
            order_no, line_nos, get_int(data, "weight_g", min_value=1), get_str(data, "size").upper(), request.user
        )
        return ok(s.parcel(parcel), status=201)


class ShippingViews:
    def __init__(self, shipping: ShippingService) -> None:
        self.shipping = shipping

    @api(*WAREHOUSE)
    def parcel(self, request, parcel_id: int):
        return ok(s.parcel(self.shipping.get_parcel(parcel_id)))

    @api(*WAREHOUSE)
    def suggest(self, request, parcel_id: int):
        return ok(s.dto(self.shipping.suggest_couriers(parcel_id)))

    @api(*WAREHOUSE)
    def book(self, request, parcel_id: int):
        courier = get_str(body(request), "courier_code", required=False)
        return ok(s.parcel(self.shipping.book(parcel_id, courier, request.user)))

    @api(*WAREHOUSE)
    def collected(self, request, parcel_id: int):
        return ok(s.parcel(self.shipping.mark_collected(parcel_id, request.user)))

    @api(*WAREHOUSE)
    def tracking(self, request):
        """Stands in for each courier's tracking webhook (FR-SH-05)."""
        data = body(request)
        update = TrackingUpdate(get_str(data, "tracking_no"), get_str(data, "status").upper(), timezone.now())
        return ok(s.parcel(self.shipping.apply_tracking(update, request.user)))

    @api(*OPS)
    def flag_late(self, request):
        return ok([s.order(o) for o in self.shipping.flag_late()])

    @api(*WAREHOUSE)
    def couriers(self, request):
        return ok([
            {"code": c.code, "name": c.name, "methods": list(c.methods), "max_weight_g": c.max_weight_g,
             "refuses": sorted(c.refused_categories), "down": c.down}
            for c in self.shipping.couriers()
        ])

    @api(*OPS)
    def outage(self, request, courier_code: str):
        """Simulate a courier outage, to try a failed booking (FR-SH-03)."""
        courier = self.shipping.set_outage(courier_code, get_bool(body(request), "down", default=True))
        return ok({"code": courier.code, "down": courier.down})
