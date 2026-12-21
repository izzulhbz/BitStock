"""API routes. Views get their service from the composition root (container)."""
from django.urls import path

from common.http import route

from . import container
from .views import AssistantViews

assistant = AssistantViews(container.assistant())

urlpatterns = [
    path("assistant/", route(GET=assistant.overview)),
    path("assistant/turns/", route(POST=assistant.ask)),
    path("assistant/turns/<int:turn_id>/", route(GET=assistant.detail)),
]
