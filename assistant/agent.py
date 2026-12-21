"""The agent's loop: ask the model, run the tools it calls, give it the results, until it answers.

The tools are the MCP server's, used through an MCP client in this process. So the assistant has the same tools,
role checks and business rules as any other AI client, and acts as the staff user who is asking.
"""
import asyncio
import json
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass

from asgiref.sync import sync_to_async
from mcp import Client
from mcp.server import MCPServer

from common.errors import UpstreamError

from . import prompt
from .chat_model import ChatModel, Reply, ToolCall

# All the assistant may use, whatever else the server comes to offer; the user's roles can only narrow it.
# Drafting is the only one that changes anything.
TOOLS = frozenset({
    "search_catalogue", "get_stock",
    "list_low_stock", "get_supplier_options", "list_purchase_orders", "draft_purchase_order",
    "list_orders", "get_order_progress", "list_late_orders",
})
MAX_TURNS = 15
TIME_LIMIT_SECONDS = 5 * 60


@dataclass(frozen=True)
class Step:
    """One tool call, as staff see it."""

    tool: str
    arguments: dict
    error: str | None = None
    purchase_order_id: int | None = None  # the draft it created


class Progress(ABC):
    """Told what the agent does as it happens, so a run that fails halfway still shows its drafts and its cost."""

    @abstractmethod
    def replied(self, reply: Reply) -> None: ...

    @abstractmethod
    def called(self, step: Step) -> None: ...


class Agent:
    def __init__(self, model: ChatModel, server_for: Callable[[str], MCPServer]) -> None:
        self._model = model
        self._server_for = server_for

    @property
    def model_name(self) -> str:
        return self._model.name

    async def run(self, username: str, messages: list[dict], progress: Progress) -> str:
        """The answer to the last message. Raises UpstreamError, with a message fit for staff, if there is none."""
        server = await sync_to_async(self._server_for)(username)
        try:
            async with asyncio.timeout(TIME_LIMIT_SECONDS), Client(server) as client:
                try:
                    return await self._loop(client, list(messages), progress)
                except UpstreamError as exc:
                    failure = exc  # raised below: the client would wrap it in an ExceptionGroup
        except TimeoutError as exc:
            raise UpstreamError("The assistant took too long and was stopped.") from exc
        raise failure

    async def _loop(self, client: Client, messages: list[dict], progress: Progress) -> str:
        offered = {tool.name: tool for tool in (await client.list_tools()).tools if tool.name in TOOLS}
        tools = [{"name": t.name, "description": t.description, "input_schema": t.input_schema}
                 for t in offered.values()]
        for _ in range(MAX_TURNS):
            reply = await self._model.reply(prompt.SYSTEM, tools, messages)
            await sync_to_async(progress.replied)(reply)
            if not reply.tool_calls:
                if not reply.text.strip():
                    raise UpstreamError("The assistant gave no answer. Try asking again.")
                return reply.text.strip()
            results = [await self._call(client, call, call.name in offered, progress) for call in reply.tool_calls]
            messages += [{"role": "assistant", "content": reply.content}, {"role": "user", "content": results}]
        raise UpstreamError(f"The assistant did not finish within {MAX_TURNS} turns.")

    @staticmethod
    async def _call(client: Client, call: ToolCall, is_offered: bool, progress: Progress) -> dict:
        """Run one tool. A failure goes back to the model as a result, so that it can correct itself."""
        if is_offered:
            result = await client.call_tool(call.name, call.arguments)
            failed, data = bool(result.is_error), result.structured_content or {}
            if failed:
                text = "\n".join(block.text for block in result.content if block.type == "text")
            else:
                text = json.dumps(data)  # as text, an empty list would be blank
        else:
            text, failed, data = f"There is no tool called {call.name}.", True, {}
        step = Step(
            tool=call.name,
            arguments=call.arguments,
            error=text if failed else None,
            purchase_order_id=data.get("purchase_order_id") if call.name == "draft_purchase_order" else None,
        )
        await sync_to_async(progress.called)(step)
        return {"type": "tool_result", "tool_use_id": call.id, "content": text, "is_error": failed}
