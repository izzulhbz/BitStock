"""Asking the assistant, and following its turns. Staff see only their own conversations."""
import logging
from collections.abc import Callable
from dataclasses import asdict
from datetime import timedelta

from asgiref.sync import async_to_sync
from django.db import IntegrityError, transaction
from django.utils import timezone

from common import ratelimit
from common.errors import Conflict, DomainError, NotFound

from . import prompt
from .agent import TIME_LIMIT_SECONDS, Agent, Progress, Step
from .chat_model import Reply
from .models import Conversation, Turn

log = logging.getLogger("assistant")

Launcher = Callable[[Callable[[], None]], None]  # runs the work, normally after returning

ABANDONED_AFTER = timedelta(seconds=2 * TIME_LIMIT_SECONDS)
HISTORY_TURNS = 10  # how far back the assistant remembers


class AssistantService:
    def __init__(self, agent: Agent | None, launch: Launcher) -> None:
        """`agent` is None when no API key is set: past chats can be read, but nothing asked."""
        self._agent = agent
        self._launch = launch

    # ---- queries
    @property
    def is_set_up(self) -> bool:
        return self._agent is not None

    def latest(self, user) -> list[Turn]:
        """The turns of the user's newest conversation, oldest first."""
        conversation = Conversation.objects.filter(user=user).first()
        return [self._current(turn) for turn in conversation.turns.all()] if conversation else []

    def turn(self, turn_id: int, user) -> Turn:
        turn = Turn.objects.filter(pk=turn_id, conversation__user=user).first()
        if turn is None:
            raise NotFound(f"Message {turn_id} not found.")
        return self._current(turn)

    # ---- commands
    def ask(self, user, question: str, conversation_id: int | None = None) -> Turn:
        """Record the question and hand it to the launcher. The answer can take longer than a web request may."""
        if self._agent is None:
            raise Conflict("The assistant is not set up. Set ANTHROPIC_API_KEY and restart the server.")
        limit = Turn._meta.get_field("question").max_length
        if len(question) > limit:
            raise DomainError(f"Keep your message to {limit} characters.", field="question")
        self._check_limits(user)
        for running in Turn.objects.filter(running_for=user):
            self._current(running)  # closes an abandoned one, which would block this
        try:
            with transaction.atomic():
                turn = Turn.objects.create(conversation=self._conversation(user, conversation_id), running_for=user,
                                           question=question, model=self._agent.model_name)
        except IntegrityError:
            raise Conflict("The assistant is still answering your last message.") from None
        ratelimit.hit("assistant_user", user.username)
        ratelimit.hit("assistant_all", "all")
        self._launch(lambda: self._answer(turn.pk))
        return self.turn(turn.pk, user)

    # ---- private
    @staticmethod
    def _check_limits(user) -> None:
        """Every question costs money."""
        wait = max(ratelimit.retry_after("assistant_user", user.username), ratelimit.retry_after("assistant_all", "all"))
        if wait:
            raise ratelimit.RateLimited(
                f"The assistant has had many questions this hour. Try again in {ratelimit.wait_text(wait)}.",
                retry_after=wait)

    @staticmethod
    def _conversation(user, conversation_id: int | None) -> Conversation:
        if conversation_id is None:
            return Conversation.objects.create(user=user)
        conversation = Conversation.objects.filter(pk=conversation_id, user=user).first()
        if conversation is None:
            raise NotFound(f"Conversation {conversation_id} not found.")
        return conversation

    def _answer(self, turn_id: int) -> None:
        turn = Turn.objects.select_related("conversation__user").get(pk=turn_id)
        user = turn.conversation.user
        try:
            messages = prompt.messages(self._history(turn), turn.question, timezone.localdate())
            turn.finish(async_to_sync(self._agent.run)(user.username, messages, _Recorder(turn)))
        except DomainError as exc:
            log.warning("Turn %s failed: %s", turn.pk, exc.message, exc_info=exc.__cause__)
            turn.fail(exc.message[:300])
        except Exception:
            log.exception("Turn %s failed", turn.pk)
            turn.fail("The assistant stopped because of an unexpected error.")
        turn.save()
        log.info("Turn %s for %s: %s, %s steps, %s + %s tokens", turn.pk, user.username, turn.status,
                 len(turn.steps), turn.input_tokens, turn.output_tokens)

    @staticmethod
    def _history(turn: Turn) -> list[tuple[str, str]]:
        earlier = turn.conversation.turns.filter(pk__lt=turn.pk).order_by("-pk")[:HISTORY_TURNS]
        return [(t.question, t.outcome()) for t in reversed(earlier)]

    @staticmethod
    def _current(turn: Turn) -> Turn:
        if turn.is_abandoned(ABANDONED_AFTER):
            turn.fail("The server stopped before the assistant finished.")
            turn.save()
        return turn


class _Recorder(Progress):
    """Saves each step on the turn as it happens, so the page can show it."""

    def __init__(self, turn: Turn) -> None:
        self._turn = turn

    def replied(self, reply: Reply) -> None:
        self._turn.input_tokens += reply.input_tokens
        self._turn.output_tokens += reply.output_tokens
        self._turn.save(update_fields=["input_tokens", "output_tokens"])

    def called(self, step: Step) -> None:
        self._turn.steps.append(asdict(step))
        if step.purchase_order_id is not None:
            self._turn.purchase_order_ids.append(step.purchase_order_id)
        self._turn.save(update_fields=["steps", "purchase_order_ids"])
