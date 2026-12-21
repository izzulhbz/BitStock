"""Composition root for the staff assistant."""
from functools import cache

from django.conf import settings

from mcp_server.container import build_server

from .agent import Agent
from .background import in_thread
from .chat_model import ClaudeModel
from .services import AssistantService


@cache
def assistant() -> AssistantService:
    agent = None
    if settings.ANTHROPIC_API_KEY:
        agent = Agent(ClaudeModel(settings.ANTHROPIC_API_KEY, settings.ASSISTANT_MODEL), build_server)
    return AssistantService(agent, in_thread)
