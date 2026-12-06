"""F3 Order query and cancellation, plus the order status rules shared by the other services.

OrderService is also Orders' StockEventListener: when Inventory reports a SKU
back in stock, back-ordered lines are reserved (FR-OP-12, FR-NT-06).
"""
from __future__ import annotations

import logging

from django.db import transaction

from common.errors import Conflict, NotFound
from common.http import roles_of
from common.roles import STAFF_ROLES
from contracts import StockEventListener, StockReservation

from ..enums import DEAD_LINE_STATUSES, LineStatus, OrderEventType, OrderStatus, PutBack
from ..events import OrderEventPublisher
from ..models import Order, OrderLine
from ..repositories import OrderRepository
from .refunds import RefundIssuer

log = logging.getLogger("orders.orders")


def is_staff(user) -> bool:
    return bool(roles_of(user) & set(STAFF_ROLES))


class OrderService(StockEventListener):
    def __init__(self, orders: OrderRepository, stock: StockReservation, refunds: RefundIssuer,
                 events: OrderEventPublisher) -> None:
        self._orders = orders
        self._stock = stock
        self._refunds = refunds
        self._events = events

    # ---- queries (FR-TR-01..03)
    def get(self, order_no: str, user) -> Order:
        order = self._orders.get(order_no)
        self.check_access(order, user)
        return order

    @staticmethod
    def check_access(order: Order, user) -> None:
        """NFR-SE-01: a customer sees only their own orders; others get 404."""
        if is_staff(user):
            return
        if order.customer.user_id != user.pk or order.status == OrderStatus.PENDING_PAYMENT:
            raise NotFound(f"Order '{order.order_no}' not found.")

    def list(self, user, customer=None, status: str | None = None) -> list[Order]:
        return self._orders.list(customer=customer, status=status)

    # ---- cancellation (FR-TR-04..06)
    def cancel(self, order_no: str, user) -> tuple[Order, list[dict]]:
        with transaction.atomic():
            order = self._orders.get(order_no, for_update=True)
            self.check_access(order, user)
            self._require_paid(order)
            lines = [line for line in order.lines.all() if line.can_cancel()]
            if not lines:
                raise Conflict(
                    f"Order {order.order_no} has nothing left to cancel. Despatched items must be returned instead."
                )
            put_back = []
            for line in lines:
                put_back += self._end_line(order, line, user, LineStatus.CANCELLED, "cancelled")
            self._after_lines_ended(order, user, "cancelled")
        return order, put_back

    def cancel_line(self, order_no: str, line_no: int, user) -> tuple[Order, list[dict]]:
        with transaction.atomic():
            order = self._orders.get(order_no, for_update=True)
            self.check_access(order, user)
            self._require_paid(order)
            line = self.line_of(order, line_no)
            put_back = self._end_line(order, line, user, LineStatus.CANCELLED, "cancelled")
            self._after_lines_ended(order, user, f"line {line_no} cancelled")
        return order, put_back

    def mark_unobtainable(self, order: Order, line: OrderLine, user, reason: str) -> list[dict]:
        """FR-FL-05: a short pick that cannot be made up: release, refund and tell the customer."""
        put_back = self._end_line(order, line, user, LineStatus.UNOBTAINABLE, f"unobtainable: {reason}")
        self._after_lines_ended(order, user, f"line {line.line_no} ({line.sku_name}) is unobtainable")
        return put_back

    # ---- status helpers used by the other services
    @staticmethod
    def line_of(order: Order, line_no: int) -> OrderLine:
        for line in order.lines.all():
            if line.line_no == line_no:
                return line
        raise NotFound(f"Order {order.order_no} has no line {line_no}.")

    def set_line_status(self, order: Order, line: OrderLine, status: str, user, note: str = "") -> None:
        before, line.status = line.status, status
        self._orders.save(line)
        self._orders.record(order, f"line {line.line_no}", before, status, user, note)

    def set_order_status(self, order: Order, status: str, user, note: str = "") -> None:
        before, order.status = order.status, status
        self._orders.save(order)
        self._orders.record(order, "order", before, status, user, note)

    def refresh(self, order: Order, user, note: str = "") -> None:
        self.set_order_status(order, order.derived_status(), user, note)

    # ---- StockEventListener
    def on_back_in_stock(self, sku_code: str) -> None:
        with transaction.atomic():
            for line in self._orders.back_ordered(sku_code):
                result = self._stock.reserve(line.ref(), line.sku_code, line.qty)
                if not result.ok:
                    break  # oldest first: later orders wait behind this one
                order = line.order
                self.set_line_status(order, line, LineStatus.RESERVED, None, "back-order reserved")
                self._events.publish(
                    OrderEventType.BACK_ORDER_RESERVED, order, f"{line.qty} x {line.sku_name} is now reserved for you."
                )
                log.info("Back-order %s reserved", line.ref())

    def on_low_stock(self, sku_code: str) -> None:
        log.info("Inventory reports low stock for %s", sku_code)

    def on_out_of_stock(self, sku_code: str) -> None:
        log.info("Inventory reports %s out of stock", sku_code)

    # ---- private
    @staticmethod
    def _require_paid(order: Order) -> None:
        if order.status == OrderStatus.PENDING_PAYMENT:
            raise Conflict(f"Order {order.order_no} is still waiting for payment.")

    def _end_line(self, order: Order, line: OrderLine, user, to: str, note: str) -> list[dict]:
        was = line.status
        line.cancel(to)  # BR-03: refuses a despatched line
        if was in (LineStatus.RESERVED, LineStatus.PICKED, LineStatus.PACKED):
            self._stock.release(line.ref())
        put_back = self._put_back(order, line)
        self._orders.save(line)
        self._orders.record(order, f"line {line.line_no}", was, to, user, note)
        refund = self._refunds.create(line, line.paid_amount(), f"line {line.line_no} {to.lower()}")
        self._refunds.issue(refund, raise_on_error=False)  # a failed refund is kept and can be retried
        return put_back

    def _put_back(self, order: Order, line: OrderLine) -> list[dict]:
        """FR-TR-06: picked units go back to their shelf; a packed line comes out of its parcel."""
        item = getattr(line, "parcel_item", None)
        if item is not None:
            parcel = item.parcel
            self._orders.delete(item)
            if not parcel.items.exists():
                self._orders.delete(parcel)
        tasks = []
        for pick in line.pick_lines.filter(qty_picked__gt=0):
            pick.put_back = PutBack.PENDING
            self._orders.save(pick)
            tasks.append({"pick_line_id": pick.pk, "unit_ref": pick.unit_ref, "location_code": pick.location_code,
                          "serial_no": pick.serial_no, "qty": pick.qty_picked})
        return tasks

    def _after_lines_ended(self, order: Order, user, detail: str) -> None:
        if all(line.status in DEAD_LINE_STATUSES for line in order.lines.all()):
            refund = self._refunds.remaining_for_order(order)
            if refund:
                self._refunds.issue(refund, raise_on_error=False)
        self.refresh(order, user)
        self._events.publish(OrderEventType.CANCELLED, order, detail)
