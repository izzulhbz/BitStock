"""The language model, behind an interface: the agent's loop never touches a vendor's library, and tests use a script."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import anthropic

from common.errors import UpstreamError


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass(frozen=True)
class Reply:
    content: list  # goes back to the model unchanged on the next turn
    tool_calls: list[ToolCall] = field(default_factory=list)
    text: str = ""
    input_tokens: int = 0
    output_tokens: int = 0


class ChatModel(ABC):
    name: str

    @abstractmethod
    async def reply(self, system: str, tools: list[dict], messages: list[dict]) -> Reply:
        """The model's next turn: tool calls, or the text of its answer.

        Raises UpstreamError, with a message fit for staff, when there is no usable reply.
        """


class ClaudeModel(ChatModel):
    MAX_TOKENS = 16_000  # for one turn, thinking included

    def __init__(self, api_key: str, name: str) -> None:
        self.name = name
        self._api_key = api_key

    async def reply(self, system: str, tools: list[dict], messages: list[dict]) -> Reply:
        try:
            async with anthropic.AsyncAnthropic(api_key=self._api_key) as client:
                message = await client.messages.create(
                    model=self.name,
                    max_tokens=self.MAX_TOKENS,
                    system=system,
                    tools=tools,
                    messages=messages,
                    output_config={"effort": "medium"},
                    cache_control={"type": "ephemeral"},  # each turn repeats the ones before it
                )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise UpstreamError("Claude did not accept the API key. Check ANTHROPIC_API_KEY.") from exc
        except (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError) as exc:
            raise UpstreamError("Claude is busy or cannot be reached. Try again in a few minutes.") from exc
        except anthropic.APIError as exc:  # e.g. no credit left, or an unknown model name
            raise UpstreamError(f"Claude refused the request: {exc.message}") from exc
        if message.stop_reason not in ("end_turn", "tool_use"):  # max_tokens, refusal, ...
            raise UpstreamError(f"Claude stopped before it finished ({message.stop_reason}).")
        return _to_reply(message)


def _to_reply(message: anthropic.types.Message) -> Reply:
    usage = message.usage
    return Reply(
        content=message.content,
        tool_calls=[ToolCall(b.id, b.name, b.input) for b in message.content if b.type == "tool_use"],
        text="".join(b.text for b in message.content if b.type == "text"),
        input_tokens=usage.input_tokens + (usage.cache_creation_input_tokens or 0) + (usage.cache_read_input_tokens or 0),
        output_tokens=usage.output_tokens,
    )
