from common.http import api, body, get_int, get_str, ok
from common.roles import STAFF_ROLES

from .models import Turn
from .services import AssistantService


class AssistantViews:
    def __init__(self, assistant: AssistantService) -> None:
        self.assistant = assistant

    @api(*STAFF_ROLES)
    def overview(self, request):
        """GET /api/assistant/ : whether it can answer, and the caller's latest conversation."""
        return ok({
            "is_set_up": self.assistant.is_set_up,
            "turns": [_turn(turn) for turn in self.assistant.latest(request.user)],
        })

    @api(*STAFF_ROLES)
    def ask(self, request):
        """POST /api/assistant/turns/ {question, conversation_id?} : answers at once; follow the turn with GET.

        Without a conversation_id it starts a new conversation.
        """
        data = body(request)
        turn = self.assistant.ask(
            request.user, get_str(data, "question"), get_int(data, "conversation_id", required=False))
        return ok(_turn(turn), status=202)

    @api(*STAFF_ROLES)
    def detail(self, request, turn_id: int):
        return ok(_turn(self.assistant.turn(turn_id, request.user)))


def _turn(turn: Turn) -> dict:
    return {
        "id": turn.pk,
        "conversation_id": turn.conversation_id,
        "status": turn.status,
        "question": turn.question,
        "answer": turn.answer,
        "error": turn.error or None,
        "steps": turn.steps,
        "purchase_order_ids": turn.purchase_order_ids,
    }
