"""Composition root for the MCP server: the only place that knows where the toolsets' services come from."""
from mcp.server import MCPServer

from inventory import container as inventory
from orders import container as orders

from .caller import Caller
from .registry import register
from .tools import CatalogueTools, OrderTools, RestockTools

INSTRUCTIONS = """\
Tools for BitStock, a computer parts shop in Singapore with one warehouse. Prices and costs are in S$.
Only draft_purchase_order changes anything. It creates a draft: tell the user that a person still has to
review and send it on the Restock page."""


def toolsets(caller: Caller) -> list[object]:
    return [
        CatalogueTools(inventory.catalogue(), inventory.reservations(), inventory.stock()),
        RestockTools(inventory.restock(), caller),
        OrderTools(orders.orders(), orders.reports(), caller),
    ]


def build_server(username: str) -> MCPServer:
    """A server that acts as this BitStock user and offers the tools their roles allow."""
    caller = Caller(username)
    # log_level=None: Django's LOGGING setting is in charge of logs, not the library.
    server = MCPServer("bitstock", title="BitStock", instructions=INSTRUCTIONS, log_level=None)
    for toolset in toolsets(caller):
        register(server, toolset, caller)
    return server
