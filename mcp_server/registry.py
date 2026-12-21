"""Turns toolset methods into MCP tools.

@tool does for a toolset what @api does for a view: it names the roles and leaves the method to call
its service. Everything that depends on the MCP library or on running outside a request is here.
"""
import json
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import wraps

from asgiref.sync import sync_to_async
from django.core.exceptions import ValidationError
from django.db import close_old_connections
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from common.errors import DomainError

from .caller import Caller

log = logging.getLogger("mcp_server")


@dataclass(frozen=True)
class ToolSpec:
    roles: tuple[str, ...]
    title: str
    writes: bool


def tool(*roles: str, title: str, writes: bool = False):
    """Mark a toolset method as a tool. Its docstring and type hints become what the AI client reads."""
    if not roles:
        raise ValueError("tool() needs at least one role.")

    def decorator(method):
        method.tool_spec = ToolSpec(roles, title, writes)
        return method

    return decorator


def register(server: MCPServer, toolset: object, caller: Caller) -> None:
    """Add the toolset's tools that the caller's roles allow."""
    for method, spec in _tools_of(toolset):
        if caller.has_any(spec.roles):
            server.add_tool(
                _guarded(method, spec, caller),
                title=spec.title,
                annotations=ToolAnnotations(
                    read_only_hint=not spec.writes,
                    destructive_hint=False,  # tools that write only add drafts
                    open_world_hint=False,
                ),
            )


def _tools_of(toolset: object) -> Iterator[tuple[Callable, ToolSpec]]:
    for name, member in vars(type(toolset)).items():
        spec = getattr(member, "tool_spec", None)
        if spec is not None:
            yield getattr(toolset, name), spec


def _guarded(method: Callable, spec: ToolSpec, caller: Caller) -> Callable:
    """The method with what a request gives a view: a role check, error mapping and a fresh database connection."""

    def call(**arguments):
        close_old_connections()
        try:
            caller.require(spec.roles)  # again on every call: roles can change while the server runs
            log.info("%s called %s", caller.username, method.__name__)
            return method(**arguments)
        except DomainError as exc:
            raise ToolError(_explain(exc)) from exc
        except ValidationError as exc:
            raise ToolError("; ".join(exc.messages)) from exc
        finally:
            close_old_connections()

    @wraps(method)  # keeps the signature and docstring, which the tool's schema is built from
    async def run(**arguments):
        return await sync_to_async(call, thread_sensitive=True)(**arguments)

    return run


def _explain(exc: DomainError) -> str:
    """The message with its details, so the model can correct itself (e.g. which orders already cover a SKU)."""
    return f"{exc.message} {json.dumps(exc.details, default=str)}" if exc.details else exc.message
