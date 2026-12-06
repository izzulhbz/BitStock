"""Orders' view plumbing: its role groups on top of the shared JSON API helpers."""
from datetime import date

from common.errors import DomainError
from common.http import (  # noqa: F401  (re-exported for the orders views)
    api,
    body,
    catalogue_query,
    get_bool,
    get_int,
    get_list,
    get_number,
    get_str,
    ok,
    query_int,
    roles_of,
    route,
)
from common.roles import (
    CUSTOMER,
    CUSTOMER_SERVICE,
    OPERATIONS_MANAGER,
    SALES_STAFF,
    STAFF_ROLES,
    WAREHOUSE_STAFF,
)

STAFF = STAFF_ROLES
ANYONE = (CUSTOMER, *STAFF_ROLES)
SALES = (SALES_STAFF, OPERATIONS_MANAGER)
WAREHOUSE = (WAREHOUSE_STAFF, OPERATIONS_MANAGER)
SERVICE = (CUSTOMER_SERVICE, OPERATIONS_MANAGER)
OPS = (OPERATIONS_MANAGER,)


def is_staff_user(user) -> bool:
    return bool(roles_of(user) & set(STAFF_ROLES))


def query_date(request, name: str) -> date | None:
    value = request.GET.get(name)
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise DomainError(f"Query parameter '{name}' must be a date like 2026-12-31.", field=name) from None
