"""F4 Pick and pack."""
from django.db import transaction

from common.errors import Conflict, DomainError
from contracts import StockReservation

from ..enums import LineStatus, OrderStatus, ParcelSize, PutBack
from ..models import Order, Parcel, ParcelItem, PickLine, PickList
from ..repositories import OrderRepository
from .order import OrderService


class FulfilmentService:
    def __init__(self, orders: OrderRepository, stock: StockReservation, order_service: OrderService) -> None:
        self._orders = orders
        self._stock = stock
        self._order_service = order_service

    def pick_queue(self) -> list[Order]:
        """FR-FL-01."""
        return self._orders.pick_queue()

    def get_pick_list(self, pick_list_id: int) -> PickList:
        return self._orders.get_pick_list(pick_list_id)

    def create_pick_list(self, order_nos: list[str], user) -> PickList:
        """FR-FL-02: one pick line per allocated stock unit, walked in location order."""
        if not order_nos:
            raise DomainError("'order_nos' needs at least one order number.", field="order_nos")
        with transaction.atomic():
            pick_list = PickList(created_by=user)
            self._orders.save(pick_list)
            for order_no in dict.fromkeys(order_nos):
                order = self._orders.get(str(order_no), for_update=True)
                lines = [line for line in order.lines.all() if line.status == LineStatus.RESERVED and not line.pick_lines.exists()]
                if not lines:
                    raise Conflict(f"Order {order.order_no} has nothing waiting to be picked.", order_no=order.order_no)
                for line in lines:
                    for a in self._stock.allocations(line.ref()):
                        self._orders.save(PickLine(pick_list=pick_list, order_line=line, unit_ref=a.unit_ref,
                                                   location_code=a.location_code, serial_no=a.serial_no, qty_to_pick=a.qty))
                if order.status == OrderStatus.PAID:
                    self._order_service.set_order_status(order, OrderStatus.PICKING, user, f"pick list {pick_list.pk}")
        return self._orders.get_pick_list(pick_list.pk)

    def confirm_pick(self, pick_line_id: int, qty: int, serial_no: str | None, user) -> PickLine:
        """FR-FL-03, FR-FL-04."""
        with transaction.atomic():
            pick = self._orders.get_pick_line(pick_line_id, for_update=True)
            line = pick.order_line
            if line.status != LineStatus.RESERVED:
                raise Conflict(f"Order line {line.ref()} is {line.status}; nothing to pick.")
            if pick.serial_no and serial_no and serial_no != pick.serial_no:
                # Any unit allocated to the same order line will do; any other serial is refused.
                sibling = line.pick_lines.filter(serial_no=serial_no, qty_picked=0, short_reason="").first()
                if sibling is not None:
                    pick = self._orders.get_pick_line(sibling.pk, for_update=True)
            if pick.serial_no and not serial_no:
                raise DomainError("This SKU is serialised: scan the unit's serial number.", field="serial_no")
            pick.confirm(qty, serial_no if pick.serial_no else None)
            self._orders.save(pick)
            order = self._orders.get(line.order.order_no, for_update=True)
            line = self._order_service.line_of(order, line.line_no)
            if all(p.is_picked() for p in line.pick_lines.all()):
                self._order_service.set_line_status(order, line, LineStatus.PICKED, user)
                self._order_service.refresh(order, user)
            self._settle(pick.pick_list)
        return pick

    def report_short(self, pick_line_id: int, reason: str, user) -> dict:
        """FR-FL-05: the unit is missing or damaged. The line becomes Unobtainable, is refunded,
        and the customer is told. Units already picked for the line go back to the shelf."""
        if not reason:
            raise DomainError("'reason' is required.", field="reason")
        with transaction.atomic():
            pick = self._orders.get_pick_line(pick_line_id, for_update=True)
            if pick.is_picked():
                raise Conflict(f"Pick line {pick.pk} is already picked.")
            pick.short_reason = reason[:200]
            self._orders.save(pick)
            order = self._orders.get(pick.order_line.order.order_no, for_update=True)
            line = self._order_service.line_of(order, pick.order_line.line_no)
            put_back = self._order_service.mark_unobtainable(order, line, user, reason)
            self._settle(pick.pick_list)
        return {"order_no": order.order_no, "line_no": line.line_no, "line_status": line.status, "put_back": put_back}

    def put_backs(self) -> list[PickLine]:
        return self._orders.pending_put_backs()

    def confirm_put_back(self, pick_line_id: int) -> PickLine:
        with transaction.atomic():
            pick = self._orders.get_pick_line(pick_line_id, for_update=True)
            if pick.put_back != PutBack.PENDING:
                raise Conflict(f"Pick line {pick.pk} has no put-back waiting.")
            pick.put_back = PutBack.DONE
            self._orders.save(pick)
        return pick

    def pack(self, order_no: str, line_nos: list[int], weight_g: int, size: str, user) -> Parcel:
        """FR-FL-06..08: whole picked lines go into a closed parcel."""
        if not line_nos:
            raise DomainError("'line_nos' needs at least one line.", field="line_nos")
        if size not in ParcelSize.values:
            raise DomainError(f"size must be one of {ParcelSize.values}.", field="size")
        with transaction.atomic():
            order = self._orders.get(order_no, for_update=True)
            lines = [self._order_service.line_of(order, n) for n in dict.fromkeys(line_nos)]
            for line in lines:
                if line.status != LineStatus.PICKED:
                    raise Conflict(f"Line {line.line_no} is {line.status}; only picked lines can be packed.",
                                   line_no=line.line_no)
            parcel = Parcel(order=order, weight_g=weight_g, size=size, packed_by=user)
            self._orders.save(parcel)
            for line in lines:
                self._orders.save(ParcelItem(parcel=parcel, order_line=line, qty=line.qty))
                self._order_service.set_line_status(order, line, LineStatus.PACKED, user, f"parcel {parcel.pk}")
            self._order_service.refresh(order, user)
        return self._orders.get_parcel(parcel.pk)

    def _settle(self, pick_list: PickList) -> None:
        pick_list = self._orders.get_pick_list(pick_list.pk)
        pick_list.refresh_done()
        self._orders.save(pick_list)
