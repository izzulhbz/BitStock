"""Order events (Observer pattern), the same way Inventory publishes stock events.

Events go out only after the database transaction commits, so a rolled-back
checkout never tells the customer their order is confirmed.
"""
import logging
from abc import ABC, abstractmethod

from django.db import transaction
from django.utils import timezone

from .dtos import OrderEvent

log = logging.getLogger("orders.events")


class OrderEventListener(ABC):
    @abstractmethod
    def on_order_event(self, event: OrderEvent) -> None: ...


class OrderEventPublisher:
    def __init__(self) -> None:
        self._listeners: list[OrderEventListener] = []

    def subscribe(self, listener: OrderEventListener) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def publish(self, type_: str, order, detail: str = "") -> None:
        event = OrderEvent(
            type=type_, order_no=order.order_no, customer_id=order.customer.customer_id, detail=detail, at=timezone.now()
        )

        def deliver() -> None:
            for listener in list(self._listeners):
                try:
                    listener.on_order_event(event)
                except Exception:  # one failing listener must not block the others
                    log.exception("Listener %r failed on %s for order %s", listener, event.type, event.order_no)

        transaction.on_commit(deliver)
