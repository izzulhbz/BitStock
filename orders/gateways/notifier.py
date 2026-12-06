"""Notifier port with email and SMS implementations.

Both are simulated: they log a masked recipient (NFR-SE-04) and keep an
in-memory outbox, so no real messages are sent in development or tests.
"""
import logging
from abc import ABC, abstractmethod
from collections import deque

from common.errors import UpstreamError

from ..privacy import mask

log = logging.getLogger("orders.notifications")


class Notifier(ABC):
    channel: str

    @abstractmethod
    def send(self, to: str, subject: str, body: str) -> None: ...


class _OutboxNotifier(Notifier):
    def __init__(self) -> None:
        self.outbox: deque[dict] = deque(maxlen=200)
        self.fail_next = 0  # tests set this to simulate failed sends

    def send(self, to: str, subject: str, body: str) -> None:
        if self.fail_next:
            self.fail_next -= 1
            raise UpstreamError(f"{self.channel} provider rejected the message.")
        self.outbox.append({"to": to, "subject": subject, "body": body})
        log.info("%s to %s: %s", self.channel, mask(to, self.channel), subject)


class EmailNotifier(_OutboxNotifier):
    channel = "EMAIL"


class SmsNotifier(_OutboxNotifier):
    channel = "SMS"
