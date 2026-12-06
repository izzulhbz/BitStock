"""Payment port and a fake provider for development and tests."""
import itertools
import logging
from abc import ABC, abstractmethod
from decimal import Decimal

from common.errors import PaymentFailed, UpstreamError

log = logging.getLogger("orders.payments")


class PaymentGateway(ABC):
    @abstractmethod
    def charge(self, amount: Decimal, token: str, idempotency_key: str) -> str:
        """Take a payment and return the provider's payment reference."""

    @abstractmethod
    def refund(self, payment_ref: str, amount: Decimal, idempotency_key: str) -> str:
        """Refund part or all of a payment and return the provider's refund reference."""


class FakePaymentGateway(PaymentGateway):
    """Behaves like a card provider's test mode.

    Token "tok_visa" (or any other) succeeds, "tok_decline" is declined and
    "tok_unavailable" simulates an outage. A repeated idempotency key returns the
    first result instead of charging again (NFR-SA-03).
    """

    DECLINE = "tok_decline"
    OUTAGE = "tok_unavailable"

    def __init__(self) -> None:
        self._seen: dict[str, str] = {}
        self._ids = itertools.count(1)
        self.payments: dict[str, Decimal] = {}
        self.refunds: dict[str, Decimal] = {}
        self.refunds_down = False  # tests switch this on to simulate a refund outage

    def charge(self, amount: Decimal, token: str, idempotency_key: str) -> str:
        if idempotency_key in self._seen:
            return self._seen[idempotency_key]
        if token == self.DECLINE:
            raise PaymentFailed("The card was declined. Try another payment method.")
        if token == self.OUTAGE:
            raise UpstreamError("The payment provider is unavailable. Try again shortly.")
        ref = f"pay_{next(self._ids):06d}"
        self._seen[idempotency_key] = ref
        self.payments[ref] = amount
        log.info("Charged %s as %s", amount, ref)
        return ref

    def refund(self, payment_ref: str, amount: Decimal, idempotency_key: str) -> str:
        if idempotency_key in self._seen:
            return self._seen[idempotency_key]
        if self.refunds_down:
            raise UpstreamError("The payment provider is unavailable. Try the refund again shortly.")
        ref = f"re_{next(self._ids):06d}"
        self._seen[idempotency_key] = ref
        self.refunds[ref] = amount
        log.info("Refunded %s on %s as %s", amount, payment_ref, ref)
        return ref
