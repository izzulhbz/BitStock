"""F7 Returns and refunds: the five-stage flow.

A return line's stage is the last stage it completed:
REQUESTED -> RECEIVED -> INSPECTION -> REFUND -> REPACKAGING -> RETURNED_TO_STOCK -> CLOSED.
A unit graded Unfit for sale goes INSPECTION -> REFUND -> CLOSED (FR-RR-10).
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone

from common.errors import Conflict, DomainError, NotFound
from contracts import StockReservation, StockReturn

from ..enums import (
    Grade,
    LineStatus,
    OrderEventType,
    RefundStatus,
    ReturnReason,
    ReturnStage,
    SHOP_FAULT_REASONS,
    UnfitOutcome,
)
from ..events import OrderEventPublisher
from ..models import Customer, Refund, ReturnLine, ReturnRequest
from ..pricing import money
from ..repositories import OrderRepository, ReturnRepository
from .order import OrderService, is_staff
from .refunds import RefundIssuer

RETURN_ADDRESS = "Bright Current Returns, 10 Changi South Lane, Singapore 486162"


class ReturnsService:
    def __init__(self, returns: ReturnRepository, orders: OrderRepository, refunds: RefundIssuer,
                 stock_return: StockReturn, reservations: StockReservation, order_service: OrderService,
                 events: OrderEventPublisher) -> None:
        self._returns = returns
        self._orders = orders
        self._refunds = refunds
        self._stock_return = stock_return
        self._reservations = reservations
        self._order_service = order_service
        self._events = events

    # ---- customer side (FR-RR-01, FR-RR-02)
    def request(self, customer: Customer, order_no: str, lines: list[dict]) -> ReturnRequest:
        if not lines:
            raise DomainError("'lines' needs at least one line to return.", field="lines")
        today = timezone.localdate()
        with transaction.atomic():
            order = self._orders.get(order_no, for_update=True)
            if order.customer_id != customer.pk:
                raise NotFound(f"Order '{order_no}' not found.")
            request = ReturnRequest(order=order)
            self._returns.save(request)
            for item in lines:
                line_no, qty, reason = item.get("line_no"), item.get("qty", 1), item.get("reason")
                if reason not in ReturnReason.values:
                    raise DomainError(f"reason must be one of {ReturnReason.values}.", field="reason")
                if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1:
                    raise DomainError("qty must be a whole number of at least 1.", field="qty")
                line = self._order_service.line_of(order, line_no)
                if line.status != LineStatus.DELIVERED or line.delivered_at is None:
                    raise Conflict(f"Line {line_no} has not been delivered, so it cannot be returned.", line_no=line_no)
                if not ReturnRequest.within_window(timezone.localtime(line.delivered_at).date(), today):
                    raise Conflict(f"Line {line_no} was delivered more than 30 days ago (BR-05).", line_no=line_no)
                left = line.qty - self._returns.returned_qty(line)
                if qty > left:
                    raise Conflict(f"Only {left} of line {line_no} can still be returned.", line_no=line_no)
                serialised = any(a.serial_no for a in self._reservations.allocations(line.ref()))
                for part in [1] * qty if serialised else [qty]:  # one return line per serialised unit
                    rl = ReturnLine(request=request, order_line=line, qty=part, reason=reason)
                    self._returns.save(rl)
                    self._orders.record(order, f"return line {rl.pk}", "", ReturnStage.REQUESTED, customer.user,
                                        f"{request.return_no}: {reason}", return_line=rl)
            self._events.publish(OrderEventType.RETURN_UPDATE, order, f"Return {request.return_no} requested.")
        return self._returns.get(request.return_no)

    def get(self, return_no: str, user) -> ReturnRequest:
        request = self._returns.get(return_no)
        if not is_staff(user) and request.order.customer.user_id != user.pk:
            raise NotFound(f"Return '{return_no}' not found.")  # NFR-SE-01
        return request

    def list(self, customer: Customer | None = None, stage: str | None = None) -> list[ReturnRequest]:
        return self._returns.list(customer=customer, stage=stage)

    # ---- stage 1: received (FR-RR-03)
    def receive(self, line_id: int, serial_no: str | None, user) -> ReturnLine:
        with transaction.atomic():
            rl = self._returns.get_line(line_id, for_update=True)
            rl.require_stage(ReturnStage.REQUESTED)
            allocations = self._reservations.allocations(rl.order_line.ref())
            serials = {a.serial_no: a for a in allocations if a.serial_no}
            if serials:
                if not serial_no:
                    raise DomainError("This SKU is serialised: enter the returned unit's serial number.", field="serial_no")
                if serial_no not in serials:
                    raise Conflict(f"Serial {serial_no} was not sold on order line {rl.order_line.ref()}.", field="serial_no")
                if serial_no in self._returns.received_serials(rl.order_line):
                    raise Conflict(f"Serial {serial_no} has already been received.", field="serial_no")
                rl.unit_ref, rl.serial_no = serials[serial_no].unit_ref, serial_no
            else:
                rl.unit_ref = allocations[0].unit_ref if allocations else ""
            rl.received_at = timezone.now()
            self._advance(rl, ReturnStage.RECEIVED, user)
        return rl

    # ---- stage 2: inspection (FR-RR-04, FR-RR-05)
    def inspect(self, line_id: int, grade: str, note: str, user) -> ReturnLine:
        if grade not in Grade.values:
            raise DomainError(f"grade must be one of {Grade.values}.", field="grade")
        with transaction.atomic():
            rl = self._returns.get_line(line_id, for_update=True)
            rl.require_stage(ReturnStage.RECEIVED)
            rl.grade, rl.note = grade, (note or "")[:255]
            self._advance(rl, ReturnStage.INSPECTION, user, f"graded {grade}")
        return rl

    def decide_unfit(self, line_id: int, refund: str, amount, outcome: str, user) -> ReturnLine:
        """Unfit for sale: staff set the refund (FULL, PARTIAL with an amount, NONE) and Discard or Reprice."""
        if outcome not in UnfitOutcome.values:
            raise DomainError(f"outcome must be one of {UnfitOutcome.values}.", field="outcome")
        with transaction.atomic():
            rl = self._returns.get_line(line_id, for_update=True)
            rl.require_stage(ReturnStage.INSPECTION)
            if rl.grade != Grade.UNFIT:
                raise Conflict(f"Return line {rl.pk} is graded {rl.grade}; only Unfit units take this decision.")
            if rl.outcome:
                raise Conflict(f"Return line {rl.pk} already has a decision ({rl.outcome}).")
            full = rl.refund_amount()
            value = self._refund_value(refund, amount, full)
            rl.outcome = outcome
            self._returns.save(rl)
            if outcome == UnfitOutcome.DISCARD and rl.unit_ref:
                self._stock_return.write_off(rl.unit_ref, "DAMAGED", rl.qty)
            # REPRICE: the unit stays out of stock and is listed for the Inventory Manager (reprice queue).
            self._orders.record(rl.order_line.order, f"return line {rl.pk}", rl.stage, rl.stage, user,
                                f"unfit: {outcome}, refund {refund}", return_line=rl)
            if value > 0:
                self._start_refund(rl, value, user)
            else:
                self._advance(rl, ReturnStage.REFUND, user, "no refund")
                self._advance(rl, ReturnStage.CLOSED, user)
        return self._returns.get_line(rl.pk)

    # ---- stage 3: refund (FR-RR-06, FR-RR-07)
    def refund(self, line_id: int, user) -> Refund:
        with transaction.atomic():
            rl = self._returns.get_line(line_id, for_update=True)
            rl.require_stage(ReturnStage.INSPECTION)
            if rl.grade == Grade.UNFIT:
                raise Conflict("Unfit units are refunded through the unfit decision.")
            existing = getattr(rl, "refund", None)
            if existing is not None:
                raise Conflict(f"Return line {rl.pk} already has refund {existing.pk} ({existing.status}).",
                               refund_id=existing.pk)
            return self._start_refund(rl, rl.refund_amount(), user)

    def approve_refund(self, refund_id: int, manager) -> Refund:
        with transaction.atomic():
            refund = self._orders.get_refund(refund_id, for_update=True)
            refund.approve(manager)
            refund.status = RefundStatus.PENDING
            self._orders.save(refund)
        return self._issue(refund, manager)

    def retry_refund(self, refund_id: int, user) -> Refund:
        refund = self._orders.get_refund(refund_id)
        if refund.status != RefundStatus.FAILED:
            raise Conflict(f"Refund {refund.pk} is {refund.status}; only a failed refund can be retried.")
        return self._issue(refund, user)

    # ---- stage 4: repackaging (FR-RR-08)
    def repackage(self, line_id: int, user) -> ReturnLine:
        with transaction.atomic():
            rl = self._returns.get_line(line_id, for_update=True)
            rl.require_stage(ReturnStage.REFUND)
            note = "no repackaging needed" if rl.grade == Grade.RESELLABLE else "repackaged"
            self._advance(rl, ReturnStage.REPACKAGING, user, note)
        return rl

    # ---- stage 5: return to inventory (FR-RR-09)
    def restock(self, line_id: int, location_code: str, user) -> ReturnLine:
        with transaction.atomic():
            rl = self._returns.get_line(line_id, for_update=True)
            rl.require_stage(ReturnStage.REPACKAGING)
            if not rl.unit_ref:
                raise Conflict(f"Return line {rl.pk} has no stock unit to restock.")
            self._stock_return.restock(rl.unit_ref, location_code, rl.qty)  # validates the location code
            self._advance(rl, ReturnStage.RETURNED_TO_STOCK, user, f"at {location_code.upper()}")
            self._advance(rl, ReturnStage.CLOSED, user)
        return rl

    def reprice_queue(self) -> list[ReturnLine]:
        return self._returns.lines(outcome=UnfitOutcome.REPRICE)

    # ---- private
    def _advance(self, rl: ReturnLine, to: str, user, note: str = "") -> None:
        before = rl.advance(to)
        self._returns.save(rl)
        order = rl.order_line.order
        self._orders.record(order, f"return line {rl.pk}", before, to, user, note, return_line=rl)
        self._events.publish(OrderEventType.RETURN_UPDATE, order,
                             f"Return {rl.request.return_no}, {rl.order_line.sku_name}: {rl.get_stage_display()}.")

    def _start_refund(self, rl: ReturnLine, amount: Decimal, user) -> Refund:
        refund = self._refunds.create(
            rl.order_line, amount, f"return {rl.request.return_no} ({rl.get_reason_display()})", return_line=rl,
            includes_delivery=rl.reason in SHOP_FAULT_REASONS, needs_approval=True,
        )
        if refund.status == RefundStatus.PENDING_APPROVAL:
            self._orders.record(rl.order_line.order, f"return line {rl.pk}", rl.stage, rl.stage, user,
                                f"refund S${refund.amount} waits for approval", return_line=rl)
            return refund
        return self._issue(refund, user)

    def _issue(self, refund: Refund, user) -> Refund:
        issued = self._refunds.issue(refund, raise_on_error=False)
        rl = refund.return_line
        if issued and rl is not None:
            rl = self._returns.get_line(rl.pk, for_update=True)
            self._advance(rl, ReturnStage.REFUND, user, f"refunded S${refund.amount}")
            if rl.grade == Grade.UNFIT:
                self._advance(rl, ReturnStage.CLOSED, user)
        return refund

    @staticmethod
    def _refund_value(kind: str, amount, full: Decimal) -> Decimal:
        if kind == "FULL":
            return full
        if kind == "NONE":
            return Decimal("0.00")
        if kind != "PARTIAL":
            raise DomainError("refund must be FULL, PARTIAL or NONE.", field="refund")
        try:
            value = money(Decimal(str(amount)))
        except (InvalidOperation, TypeError):
            raise DomainError("'amount' must be a number for a partial refund.", field="amount") from None
        if not 0 < value <= full:
            raise DomainError(f"A partial refund must be more than 0 and at most S${full}.", field="amount")
        return value
