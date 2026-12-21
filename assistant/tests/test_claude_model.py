"""ClaudeModel against a fake API: what it sends, and how it reads replies and errors. No network."""
import json
from unittest.mock import patch

import anthropic
from asgiref.sync import async_to_sync
from django.test import SimpleTestCase

from common.errors import UpstreamError
from assistant.chat_model import ClaudeModel

httpx = anthropic._base_client.httpx2  # the HTTP library the SDK uses


class ClaudeModelTests(SimpleTestCase):
    def ask(self, status: int, answer: dict):
        def respond(request):
            self.sent = json.loads(request.content)
            return httpx.Response(status, json=answer)

        real = anthropic.AsyncAnthropic

        def client(**options):
            http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
            return real(**options, http_client=http, max_retries=0)

        tools = [{"name": "get_stock", "description": "Stock", "input_schema": {"type": "object"}}]
        with patch("assistant.chat_model.anthropic.AsyncAnthropic", client):
            return async_to_sync(ClaudeModel("test-key", "claude-opus-5-5").reply)(
                "Be brief.", tools, [{"role": "user", "content": "Go"}])

    @staticmethod
    def message(stop_reason: str, *content: dict) -> dict:
        return {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
                "content": list(content), "stop_reason": stop_reason, "stop_sequence": None,
                "usage": {"input_tokens": 5, "output_tokens": 7, "cache_read_input_tokens": 20}}

    def test_a_tool_call(self):
        reply = self.ask(200, self.message(
            "tool_use",
            {"type": "thinking", "thinking": "", "signature": "sig"},
            {"type": "tool_use", "id": "t1", "name": "get_stock", "input": {"sku_code": "A"}},
        ))
        [call] = reply.tool_calls
        self.assertEqual((call.id, call.name, call.arguments), ("t1", "get_stock", {"sku_code": "A"}))
        self.assertEqual(len(reply.content), 2)  # the thinking goes back too
        self.assertEqual((reply.input_tokens, reply.output_tokens), (25, 7))
        self.assertEqual((self.sent["model"], self.sent["system"]), ("claude-opus-5-5", "Be brief."))

    def test_replies_that_cannot_be_used(self):
        def error(kind):
            return {"type": "error", "error": {"type": kind, "message": "Your credit balance is too low"}}

        cases = [
            (200, self.message("refusal"), "refusal"),
            (200, self.message("max_tokens"), "max_tokens"),
            (401, error("authentication_error"), "API key"),
            (400, error("invalid_request_error"), "credit balance"),
            (529, error("overloaded_error"), "busy"),
        ]
        for status, answer, expected in cases:
            with self.subTest(status=status, expected=expected), self.assertRaises(UpstreamError) as caught:
                self.ask(status, answer)
            self.assertIn(expected, caught.exception.message)
