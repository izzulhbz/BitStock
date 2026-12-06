"""Inventory's view plumbing: its role names on top of the shared JSON API helpers."""
from common import http
from common.http import (  # noqa: F401  (re-exported for the inventory views)
    body,
    catalogue_query,
    error,
    get_bool,
    get_int,
    get_list,
    get_number,
    get_str,
    ok,
    only,
    query_bool,
    query_int,
    roles_of,
    route,
)
from common.roles import INVENTORY_MANAGER as MANAGER
from common.roles import WAREHOUSE_STAFF as STAFF

ANY_ROLE = (MANAGER, STAFF)


def is_manager(user) -> bool:
    return MANAGER in roles_of(user)


def api(*roles: str):
    """Inventory endpoints default to any Inventory role."""
    return http.api(*(roles or ANY_ROLE))
