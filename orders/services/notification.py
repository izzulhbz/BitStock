"""F6 Customer notifications. Listens to order events (Observer)."""
import logging
from collections import defaultdict

from django.utils import timezone

from common.errors import DomainError

from ..dtos import OrderEvent
from ..enums import RECEIPT_EVENTS, Channel, Frequency, NotificationOutcome, OrderEventType
from ..events import OrderEventListener
from ..gateways import Notifier
from ..models import DIGEST, Customer, NotificationRecord
from ..repositories import CustomerRepository, NotificationLog

log = logging.getLogger("orders.notifications")
MAX_ATTEMPTS = 3  # FR-NT-05


class NotificationService(OrderEventListener):
    def __init__(self, customers: CustomerRepository, notifiers: list[Notifier], log_: NotificationLog) -> None:
        self._customers = customers
        self._notifiers = {n.channel: n for n in notifiers}
        self._log = log_

    def on_order_event(self, event: OrderEvent) -> None:
        customer = self._customers.get(event.customer_id)
        subject = f"Order {event.order_no}: {OrderEventType(event.type).label}"
        body = f"Hello {customer.name},\n\n{event.detail}\n\nBright Current"
        if event.type in RECEIPT_EVENTS:
            # FR-NT-04: receipts always go by email, whatever the preferences.
            self._deliver(customer, event, Channel.EMAIL, subject, body)
            return
        prefs = self._customers.preferences(customer)
        if not prefs.wants(event.type):
            return
        for channel in prefs.channels:
            if prefs.frequency == Frequency.DAILY_DIGEST:
                self._log.append(self._record(customer, event, channel, subject, body, NotificationOutcome.QUEUED))
            else:
                self._deliver(customer, event, channel, subject, body)

    def send_digests(self) -> int:
        """FR-NT-03: one message per customer and channel for everything queued. Returns messages sent."""
        groups: dict[tuple[int, str], list[NotificationRecord]] = defaultdict(list)
        for record in self._log.queued():
            groups[(record.customer_id, record.channel)].append(record)
        sent = 0
        for (_, channel), records in groups.items():
            customer = records[0].customer
            subject = f"Your Bright Current updates ({len(records)})"
            body = "\n".join(f"- {r.subject}" for r in records)
            digest = self._deliver(customer, None, channel, subject, body, digest_of=len(records))
            if digest.outcome == NotificationOutcome.SENT:
                sent += 1
                for r in records:
                    r.outcome, r.sent_at = NotificationOutcome.SENT, digest.sent_at
                    r.save(update_fields=["outcome", "sent_at"])
        return sent

    def recent(self, customer: Customer | None = None) -> list[NotificationRecord]:
        return self._log.recent(customer)

    # ---- private
    def _deliver(self, customer: Customer, event: OrderEvent | None, channel: str, subject: str, body: str,
                 digest_of: int = 0) -> NotificationRecord:
        record = self._record(customer, event, channel, subject, body, NotificationOutcome.FAILED, digest_of)
        to = customer.email if channel == Channel.EMAIL else customer.phone
        if not to:
            record.outcome = NotificationOutcome.SKIPPED
        else:
            for attempt in range(1, MAX_ATTEMPTS + 1):
                record.attempts = attempt
                try:
                    self._notifiers[channel].send(to, subject, body)
                except DomainError as exc:
                    record.error = exc.message[:255]
                    continue
                record.outcome, record.error, record.sent_at = NotificationOutcome.SENT, "", timezone.now()
                break
            if record.outcome == NotificationOutcome.FAILED:
                log.warning("Notification to customer %s failed after %s attempts", customer.customer_id, MAX_ATTEMPTS)
        self._log.append(record)
        return record

    @staticmethod
    def _record(customer, event, channel, subject, body, outcome, digest_of=0) -> NotificationRecord:
        return NotificationRecord(
            customer=customer,
            event=event.type if event else DIGEST,
            channel=channel,
            order_no=event.order_no if event else "",
            subject=subject[:200],
            body=body,
            outcome=outcome,
            digest_of=digest_of,
        )
