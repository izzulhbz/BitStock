"""Stock events (Observer pattern).

The publisher notifies every subscribed StockEventListener without knowing who
they are. Events are delivered only after the database transaction commits, so
a rolled-back reservation never sends an alert.
"""
import logging
from collections import deque
from datetime import datetime

from django.db import transaction
from django.utils import timezone

from contracts import StockEventListener

log = logging.getLogger("inventory.events")


class StockEventPublisher:
    def __init__(self) -> None:
        self._listeners: list[StockEventListener] = []

    def subscribe(self, listener: StockEventListener) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def publish_low_stock(self, sku_code: str) -> None:
        self._publish("on_low_stock", sku_code)

    def publish_out_of_stock(self, sku_code: str) -> None:
        self._publish("on_out_of_stock", sku_code)

    def publish_back_in_stock(self, sku_code: str) -> None:
        self._publish("on_back_in_stock", sku_code)

    def _publish(self, method: str, sku_code: str) -> None:
        def deliver() -> None:
            for listener in list(self._listeners):
                try:
                    getattr(listener, method)(sku_code)
                except Exception:  # one failing listener must not block the others
                    log.exception("Listener %r failed on %s(%s)", listener, method, sku_code)

        transaction.on_commit(deliver)


class RecentEventsListener(StockEventListener):
    """Stand-in for the Orders module's listener: keeps the latest events in memory.

    Lets you watch FR-SR-07 notifications through GET /api/orders-sim/events/.
    """

    def __init__(self, size: int = 100) -> None:
        self._events: deque[dict] = deque(maxlen=size)

    def _record(self, event: str, sku_code: str) -> None:
        at: datetime = timezone.now()
        self._events.appendleft({"event": event, "sku_code": sku_code, "at": at})
        log.info("Stock event %s for %s", event, sku_code)

    def on_low_stock(self, sku_code: str) -> None:
        self._record("LOW_STOCK", sku_code)

    def on_out_of_stock(self, sku_code: str) -> None:
        self._record("OUT_OF_STOCK", sku_code)

    def on_back_in_stock(self, sku_code: str) -> None:
        self._record("BACK_IN_STOCK", sku_code)

    def recent(self) -> list[dict]:
        return list(self._events)

    def clear(self) -> None:
        self._events.clear()
