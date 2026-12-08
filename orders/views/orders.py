"""F3 Order query and cancellation."""
from ..services import CustomerService, OrderService
from . import serializers as s
from .base import ANYONE, api, is_staff_user, ok


class OrderViews:
    def __init__(self, orders: OrderService, customers: CustomerService) -> None:
        self.orders = orders
        self.customers = customers

    @api(*ANYONE)
    def list(self, request):
        """FR-TR-01, FR-TR-02. Staff filter by ?order_no=, ?customer_id= or ?status=."""
        user = request.user
        if not is_staff_user(user):
            return ok([s.order(o) for o in self.orders.list(user, customer=self.customers.for_user(user))])
        if request.GET.get("order_no"):
            return ok([s.order(self.orders.get(request.GET["order_no"], user))])
        customer_id = request.GET.get("customer_id")
        customer = self.customers.get(customer_id) if customer_id else None
        return ok([s.order(o) for o in self.orders.list(user, customer=customer, status=request.GET.get("status"))])

    @api(*ANYONE)
    def detail(self, request, order_no: str):
        order = self.orders.get(order_no, request.user)
        data = s.order(order, detail=True)
        if is_staff_user(request.user):
            data["pick_lines"] = s.order_pick_lines(order)  # shelf locations and unit refs are for staff only
        return ok(data)

    @api(*ANYONE)
    def cancel(self, request, order_no: str):
        order, put_back = self.orders.cancel(order_no, request.user)
        return ok({"order": s.order(self.orders.get(order.order_no, request.user), detail=True), "put_back": put_back})

    @api(*ANYONE)
    def cancel_line(self, request, order_no: str, line_no: int):
        order, put_back = self.orders.cancel_line(order_no, line_no, request.user)
        return ok({"order": s.order(self.orders.get(order.order_no, request.user), detail=True), "put_back": put_back})
