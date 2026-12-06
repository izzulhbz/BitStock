"""Issuing refunds through the payment gateway, shared by cancellations and returns."""
import logging
from decimal import Decimal

from common.errors import DomainError, UpstreamError

from ..enums import OrderEventType, RefundStatus
from ..events import OrderEventPublisher
from ..gateways import PaymentGateway
from ..models import OrderLine, Refund, ReturnLine
from ..pricing import money
from ..repositories import OrderRepository

log = logging.getLogger("orders.refunds")


class RefundIssuer:
    def __init__(self, orders: OrderRepository, payments: PaymentGateway, events: OrderEventPublisher, approval_limit: Decimal):
        self._orders = orders
        self._payments = payments
        self._events = events
        self.approval_limit = approval_limit

    @staticmethod
    def line_ceiling(line: OrderLine) -> Decimal:
        """NFR-SA-04: most that can ever be refunded for a line (its price with GST and its delivery share)."""
        committed = sum(
            (r.amount for r in line.refunds.all() if r.status != RefundStatus.FAILED), Decimal("0.00")
        )
        return line.paid_amount() + line.delivery_share() - committed

    def create(self, line: OrderLine, amount: Decimal, reason: str, return_line: ReturnLine | None = None,
               includes_delivery: bool = False, needs_approval: bool = False) -> Refund:
        payment = line.order.payment
        amount = money(min(amount, self.line_ceiling(line), payment.refundable()))
        if amount <= 0:
            raise DomainError("Nothing is left to refund for this line.", line_no=line.line_no)
        status = (
            RefundStatus.PENDING_APPROVAL
            if needs_approval and Refund.needs_approval(amount, self.approval_limit)
            else RefundStatus.PENDING
        )
        refund = Refund(
            payment=payment,
            order_line=line,
            return_line=return_line,
            amount=amount,
            includes_delivery=includes_delivery,
            reason=reason[:120],
            status=status,
        )
        self._orders.save(refund)
        return refund

    def issue(self, refund: Refund, raise_on_error: bool = True) -> bool:
        """Send the refund to the gateway. Returns True when issued; records the error otherwise."""
        try:
            ref = self._payments.refund(refund.payment.gateway_ref, refund.amount, f"refund-{refund.pk}")
        except UpstreamError as exc:
            refund.status, refund.error = RefundStatus.FAILED, exc.message[:255]
            self._orders.save(refund)
            log.warning("Refund %s failed: %s", refund.pk, exc.message)
            if raise_on_error:
                raise UpstreamError(f"Refund {refund.pk} could not be issued: {exc.message}", refund_id=refund.pk) from None
            return False
        refund.mark_issued(ref)
        self._orders.save(refund)
        order = refund.payment.order
        self._events.publish(OrderEventType.REFUND_ISSUED, order, f"S${refund.amount} refunded: {refund.reason}.")
        return True

    def remaining_for_order(self, order) -> Refund | None:
        """Refund whatever is still held on a fully cancelled order (its delivery charge and rounding)."""
        payment = getattr(order, "payment", None)
        if payment is None or payment.refundable() <= 0:
            return None
        refund = Refund(
            payment=payment, amount=payment.refundable(), includes_delivery=True,
            reason="order cancelled: delivery charge", status=RefundStatus.PENDING,
        )
        self._orders.save(refund)
        return refund
