"""The assistant with a scripted model. The MCP server, services and database behind it are the real ones."""
import json
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from assistant import agent as agent_module
from assistant import urls
from assistant.agent import TOOLS, Agent
from assistant.models import Conversation, Turn, TurnStatus
from assistant.services import ABANDONED_AFTER, HISTORY_TURNS, AssistantService
from common import ratelimit
from common.errors import Conflict, DomainError, NotFound, UpstreamError
from inventory.enums import POStatus
from inventory.models import PurchaseOrder
from inventory.tests import factories as inv
from mcp_server.container import build_server
from orders.tests import factories as f

from .scripted import NEVER, ScriptedModel, calls, says


def at_once(work) -> None:
    work()


class AssistantTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # As Django's own test client does: closing the connection would end the test's transaction.
        cls.enterClassContext(patch("mcp_server.registry.close_old_connections"))

    def setUp(self):
        self.user = f.warehouse()
        inv.batch_sku("RES-10K", reorder_point=10)
        self.supplier = inv.supplier("Fast", lead=2)
        inv.container.suppliers().link_sku(self.supplier.pk, "RES-10K", "1.00")

    def draft(self, qty=100, sku_code="RES-10K") -> tuple[str, dict]:
        return "draft_purchase_order", {
            "supplier_id": self.supplier.pk, "lines": [{"sku_code": sku_code, "qty": qty}]}

    @staticmethod
    def service(model: ScriptedModel, launch=at_once) -> AssistantService:
        return AssistantService(Agent(model, build_server), launch)

    def ask(self, *script, question="Hello", user=None) -> tuple[Turn, ScriptedModel]:
        model = ScriptedModel(*script)
        return self.service(model).ask(user or self.user, question), model


class LoopTests(AssistantTestCase):
    def test_from_low_stock_to_a_draft_and_an_answer(self):
        turn, _ = self.ask(
            calls(("list_low_stock", {})),
            calls(("get_supplier_options", {"sku_code": "RES-10K"})),
            calls(self.draft()),
            says("I drafted one purchase order."),
            question="Restock what is low",
        )
        self.assertEqual((turn.status, turn.answer, turn.error),
                         (TurnStatus.DONE, "I drafted one purchase order.", ""))
        self.assertEqual([s["tool"] for s in turn.steps],
                         ["list_low_stock", "get_supplier_options", "draft_purchase_order"])
        self.assertEqual((turn.input_tokens, turn.output_tokens), (400, 40))
        po = PurchaseOrder.objects.get(pk=turn.purchase_order_ids[0])
        self.assertEqual((po.status, po.created_by), (POStatus.DRAFT, self.user))

    def test_every_call_in_a_reply_gets_its_result_in_one_message(self):
        _, model = self.ask(calls(("list_low_stock", {}), ("get_stock", {"sku_code": "RES-10K"})), says())
        [low, stock] = model.results()
        self.assertEqual([low["tool_use_id"], stock["tool_use_id"]], [b["id"] for b in model.messages[1]["content"]])
        self.assertEqual(json.loads(stock["content"])["available"], 0)

    def test_the_model_is_told_when_there_is_nothing(self):
        _, model = self.ask(calls(("list_purchase_orders", {})), says())
        self.assertEqual(json.loads(model.results()[0]["content"]), {"result": []})

    def test_a_broken_business_rule_goes_back_to_the_model(self):
        inv.batch_sku("OTHER")
        turn, model = self.ask(calls(self.draft(sku_code="OTHER")), says())
        [result] = model.results()
        self.assertTrue(result["is_error"])
        self.assertIn("does not supply OTHER", result["content"])
        self.assertIn("does not supply OTHER", turn.steps[0]["error"])
        self.assertEqual((turn.status, turn.purchase_order_ids), (TurnStatus.DONE, []))


class RoleTests(AssistantTestCase):
    def test_each_role_gets_the_tools_it_may_use(self):
        order_tools = {"search_catalogue", "list_orders", "get_order_progress"}
        for user, expected in [
            (inv.manager(), TOOLS - {"list_late_orders"}),
            (f.sales(), order_tools),
            (f.ops(), order_tools | {"list_late_orders"}),
        ]:
            with self.subTest(user=user.username):
                self.assertEqual(self.ask(says(), user=user)[1].tools, expected)

    def test_it_cannot_call_a_tool_that_it_was_not_offered(self):
        turn, _ = self.ask(calls(self.draft(), ("send_purchase_order", {"id": 1})), says(), user=f.sales())
        self.assertTrue(all("There is no tool" in s["error"] for s in turn.steps))
        self.assertFalse(PurchaseOrder.objects.exists())


class ConversationTests(AssistantTestCase):
    def test_a_follow_up_is_sent_with_the_chat_so_far(self):
        model = ScriptedModel(says("Seven."), says("Fast, at S$1.00."))
        service = self.service(model)
        first = service.ask(self.user, "How many RES-10K do we have?")
        second = service.ask(self.user, "Who sells it?", first.conversation_id)
        [asked, answered, now] = model.messages
        self.assertEqual((asked["content"], answered["content"]), ("How many RES-10K do we have?", "Seven."))
        self.assertIn("Who sells it?", now["content"])
        self.assertEqual(service.latest(self.user), [first, second])

    def test_without_a_conversation_it_starts_afresh(self):
        model = ScriptedModel(says(), says())
        service = self.service(model)
        service.ask(self.user, "First")
        second = service.ask(self.user, "Second")
        self.assertEqual(len(model.messages), 1)
        self.assertEqual(service.latest(self.user), [second])

    def test_after_a_failure_it_still_knows_what_it_drafted(self):
        model = ScriptedModel(calls(self.draft()), UpstreamError("Claude is busy."), says())
        service = self.service(model)
        failed = service.ask(self.user, "Restock RES-10K")
        self.assertEqual((failed.status, failed.error, failed.input_tokens), (TurnStatus.FAILED, "Claude is busy.", 100))
        service.ask(self.user, "Try again", failed.conversation_id)
        self.assertIn(f"already drafted purchase order {failed.purchase_order_ids[0]}", model.messages[1]["content"])

    def test_it_remembers_a_limited_number_of_turns(self):
        chat = Conversation.objects.create(user=self.user)
        for n in range(HISTORY_TURNS + 3):
            Turn.objects.create(conversation=chat, question=f"Q{n}", answer="A", status=TurnStatus.DONE)
        model = ScriptedModel(says())
        self.service(model).ask(self.user, "Now", chat.pk)
        self.assertEqual((len(model.messages), model.messages[0]["content"]), (2 * HISTORY_TURNS + 1, "Q3"))

    def test_staff_cannot_reach_each_others_chats(self):
        mine, _ = self.ask(says())
        other, service = f.sales(), self.service(ScriptedModel(says()))
        self.assertEqual(service.latest(other), [])
        with self.assertRaises(NotFound):
            service.turn(mine.pk, other)
        with self.assertRaises(NotFound):
            service.ask(other, "What did they ask?", mine.conversation_id)


class LimitTests(AssistantTestCase):
    def test_an_unexpected_error_is_not_shown_to_staff(self):
        with self.assertLogs("assistant", "ERROR"):
            turn, _ = self.ask(RuntimeError("secret detail"))
        self.assertEqual(turn.status, TurnStatus.FAILED)
        self.assertNotIn("secret", turn.error)

    def test_a_model_that_never_finishes_or_answers_is_stopped(self):
        with patch.object(agent_module, "MAX_TURNS", 3):
            turn, _ = self.ask(*[calls(("list_low_stock", {})) for _ in range(5)])
        self.assertIn("3 turns", turn.error)
        with patch.object(agent_module, "TIME_LIMIT_SECONDS", 0.5):
            turn, _ = self.ask(calls(self.draft()), NEVER)
        self.assertIn("too long", turn.error)
        self.assertEqual(len(turn.purchase_order_ids), 1)
        self.assertIn("no answer", self.ask(says(" "))[0].error)

    def test_one_question_at_a_time_for_each_user_unless_it_was_abandoned(self):
        service = self.service(ScriptedModel(), launch=lambda work: None)  # never does the work
        first = service.ask(self.user, "One")
        with self.assertRaises(Conflict):
            service.ask(self.user, "Two")
        self.assertEqual(Conversation.objects.count(), 1)  # the refused question left nothing behind
        service.ask(f.sales(), "Someone else may ask")

        Turn.objects.filter(pk=first.pk).update(started_at=timezone.now() - ABANDONED_AFTER - timedelta(seconds=1))
        service.ask(self.user, "Two")
        self.assertEqual(service.turn(first.pk, self.user).status, TurnStatus.FAILED)

    def test_a_question_that_is_too_long_is_refused(self):
        with self.assertRaises(DomainError):
            self.service(ScriptedModel()).ask(self.user, "x" * 1001)

    @override_settings(RATE_LIMIT_ENABLED=True, RATE_LIMITS={"assistant_user": (1, 60), "assistant_all": (2, 60)})
    def test_questions_are_limited_because_each_one_is_billed(self):
        others = [f.sales(), f.ops()]
        for name, ident in [("assistant_all", "all")] + [("assistant_user", u.username) for u in (self.user, *others)]:
            ratelimit.reset(name, ident)
            self.addCleanup(ratelimit.reset, name, ident)
        self.ask(says())
        with self.assertRaises(ratelimit.RateLimited):  # this user's limit
            self.ask(says())
        self.ask(says(), user=others[0])
        with self.assertRaises(ratelimit.RateLimited):  # everyone's limit
            self.ask(says(), user=others[1])


class ApiTests(AssistantTestCase):
    def use(self, service: AssistantService) -> None:
        self.enterContext(patch.object(urls.assistant, "assistant", service))

    def post(self, **data):
        return self.client.post("/api/assistant/turns/", data, content_type="application/json")

    def test_ask_then_follow_the_turn(self):
        self.use(self.service(ScriptedModel(calls(self.draft()), says("Ready."), says("Yes."))))
        self.client.force_login(self.user)
        asked = self.post(question="Restock RES-10K")
        self.assertEqual(asked.status_code, 202)
        turn = self.client.get(f"/api/assistant/turns/{asked.json()['id']}/").json()
        self.assertEqual((turn["status"], turn["answer"], len(turn["purchase_order_ids"])), ("DONE", "Ready.", 1))
        self.post(question="Sure?", conversation_id=turn["conversation_id"])
        overview = self.client.get("/api/assistant/").json()
        self.assertEqual((overview["is_set_up"], [t["answer"] for t in overview["turns"]]), (True, ["Ready.", "Yes."]))

    def test_without_an_api_key_it_says_so(self):
        self.use(AssistantService(None, at_once))
        self.client.force_login(self.user)
        self.assertEqual(self.client.get("/api/assistant/").json(), {"is_set_up": False, "turns": []})
        response = self.post(question="Hello")
        self.assertEqual(response.status_code, 409)
        self.assertIn("ANTHROPIC_API_KEY", response.json()["error"])

    def test_customers_and_empty_questions_are_refused(self):
        self.use(self.service(ScriptedModel()))
        self.client.force_login(f.customer().user)
        self.assertEqual(self.client.get("/api/assistant/").status_code, 403)
        self.assertEqual(self.post(question="Hi").status_code, 403)
        self.client.force_login(self.user)
        self.assertEqual(self.post(question="  ").status_code, 400)
