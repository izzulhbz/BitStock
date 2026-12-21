"""A Conversation belongs to one staff user. Each Turn is one question, what the assistant did, and its answer."""
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


class TurnStatus(models.TextChoices):
    RUNNING = "RUNNING", "Running"
    DONE = "DONE", "Done"
    FAILED = "FAILED", "Failed"


class Conversation(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    started_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-id"]

    def __str__(self) -> str:
        return f"Conversation {self.pk}"


class Turn(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="turns")
    # The user while the turn is running, then empty. Unique, so the database allows each user one at a time.
    running_for = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, related_name="+", editable=False)
    status = models.CharField(max_length=8, choices=TurnStatus.choices, default=TurnStatus.RUNNING)
    question = models.CharField(max_length=1000)
    answer = models.TextField(blank=True)
    error = models.CharField(max_length=300, blank=True)
    steps = models.JSONField(default=list)  # the tools it called, in order
    purchase_order_ids = models.JSONField(default=list)  # the drafts it created
    model = models.CharField(max_length=60)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"Turn {self.pk}"

    def finish(self, answer: str) -> None:
        self.answer = answer
        self._close(TurnStatus.DONE)

    def fail(self, reason: str) -> None:
        self.error = reason
        self._close(TurnStatus.FAILED)

    def is_abandoned(self, limit: timedelta) -> bool:
        """Still marked as running long after it must have ended, e.g. because the server restarted."""
        return self.status == TurnStatus.RUNNING and timezone.now() - self.started_at > limit

    def outcome(self) -> str:
        """What the assistant is told it said, on later turns. After a failure it must still know what it drafted."""
        if self.status == TurnStatus.DONE:
            return self.answer
        drafted = ", ".join(str(po_id) for po_id in self.purchase_order_ids)
        return "I could not finish this." + (f" I had already drafted purchase order {drafted}." if drafted else "")

    def _close(self, status: TurnStatus) -> None:
        self.status = status
        self.running_for = None
        self.finished_at = timezone.now()
