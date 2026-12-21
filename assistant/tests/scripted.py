"""A model that follows a script, so the assistant can be tested without an API key, a network or a bill."""
import asyncio
import itertools

from assistant.chat_model import ChatModel, Reply, ToolCall

_ids = itertools.count(1)
NEVER = object()  # a reply that does not come


def calls(*tools: tuple[str, dict]) -> Reply:
    tool_calls = [ToolCall(f"call_{next(_ids)}", name, arguments) for name, arguments in tools]
    content = [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments} for c in tool_calls]
    return Reply(content, tool_calls, input_tokens=100, output_tokens=10)


def says(text: str = "Done.") -> Reply:
    return Reply([{"type": "text", "text": text}], text=text, input_tokens=100, output_tokens=10)


class ScriptedModel(ChatModel):
    """Gives the scripted replies in order; raises those that are exceptions. Keeps what it was sent."""

    name = "scripted"

    def __init__(self, *script: Reply | Exception) -> None:
        self._script = list(script)
        self.tools: set[str] = set()
        self.messages: list[dict] = []

    async def reply(self, system, tools, messages) -> Reply:
        self.tools, self.messages = {t["name"] for t in tools}, list(messages)
        turn = self._script.pop(0)
        if isinstance(turn, Exception):
            raise turn
        if turn is NEVER:
            await asyncio.Event().wait()
        return turn

    def results(self) -> list[dict]:
        """The tool results in the last message it was sent."""
        return self.messages[-1]["content"]
