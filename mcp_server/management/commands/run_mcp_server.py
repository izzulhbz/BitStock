"""python manage.py run_mcp_server --user staff

Speaks MCP over stdin and stdout, for an AI client on this computer that starts it as a subprocess.
Nothing else may be written to stdout; logs go to stderr.
"""
from django.core.management.base import BaseCommand, CommandError

from common.errors import DomainError
from common.roles import STAFF_ROLES
from mcp_server.caller import Caller
from mcp_server.container import build_server


class Command(BaseCommand):
    help = "Run the MCP server over stdio, acting as one staff user."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--user", required=True, help="Username to act as. Their roles decide which tools are offered.")

    def handle(self, *args, user: str, **options) -> None:
        try:
            Caller(user).require(STAFF_ROLES)
        except DomainError as exc:
            raise CommandError(exc.message) from exc
        build_server(user).run()
