"""Following customer orders (read-only, without customers' personal details)."""
from typing import Annotated

from django.utils import timezone
from pydantic import Field

from common.roles import OPERATIONS_MANAGER, STAFF_ROLES
from orders.enums import OrderStatus
from orders.services import OrderReportService, OrderService

from ..caller import Caller
from ..registry import tool
from ..results import LateOrder, OrderPage, OrderProgress, OrderSummary


class OrderTools:
    def __init__(self, orders: OrderService, reports: OrderReportService, caller: Caller) -> None:
        self._orders = orders
        self._reports = reports
        self._caller = caller

    @tool(*STAFF_ROLES, title="List customer orders")
    def list_orders(
        self, status: OrderStatus | None = None, limit: Annotated[int, Field(ge=1, le=50)] = 20
    ) -> OrderPage:
        """Paid customer orders, newest first, optionally with one status. PAID orders are waiting to be picked."""
        today = timezone.localdate()
        found = self._orders.list(self._caller.user(), status=status)
        return OrderPage(total_matches=len(found), orders=[OrderSummary.of(order, today) for order in found[:limit]])

    @tool(*STAFF_ROLES, title="Check an order's progress")
    def get_order_progress(self, order_no: str) -> OrderProgress:
        """One order's status, promised date, lines and parcels with their tracking numbers."""
        return OrderProgress.of(self._orders.get(order_no, self._caller.user()), timezone.localdate())

    @tool(OPERATIONS_MANAGER, title="List late orders")
    def list_late_orders(self) -> list[LateOrder]:
        """Open orders past their promised delivery date."""
        return [
            LateOrder(row["order_no"], row["status"], row["promised_date"], row["days_late"])
            for row in self._reports.late_orders()
        ]
