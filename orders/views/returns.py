"""F7 Returns and refunds."""
from common.roles import CUSTOMER

from ..enums import RefundStatus
from ..services import RETURN_ADDRESS, CustomerService, ReturnsService
from . import serializers as s
from .base import ANYONE, OPS, SERVICE, api, body, get_list, get_number, get_str, is_staff_user, ok


class ReturnViews:
    def __init__(self, returns: ReturnsService, customers: CustomerService) -> None:
        self.returns = returns
        self.customers = customers

    @api(CUSTOMER)
    def request_return(self, request):
        data = body(request)
        customer = self.customers.for_user(request.user)
        ret = self.returns.request(customer, get_str(data, "order_no"), get_list(data, "lines"))
        return ok({**s.return_request(ret), "instructions": (
            f"Pack the items with a note of {ret.return_no} and send them to {RETURN_ADDRESS}."
        )}, status=201)

    @api(*ANYONE)
    def list(self, request):
        if is_staff_user(request.user):
            return ok([s.return_request(r) for r in self.returns.list(stage=request.GET.get("stage"))])
        return ok([s.return_request(r) for r in self.returns.list(customer=self.customers.for_user(request.user))])

    @api(*ANYONE)
    def detail(self, request, return_no: str):
        return ok(s.return_request(self.returns.get(return_no, request.user), detail=True))

    @api(*SERVICE)
    def receive(self, request, line_id: int):
        line = self.returns.receive(line_id, get_str(body(request), "serial_no", required=False), request.user)
        return ok(s.return_line(line))

    @api(*SERVICE)
    def inspect(self, request, line_id: int):
        data = body(request)
        line = self.returns.inspect(line_id, get_str(data, "grade").upper(), get_str(data, "note", required=False), request.user)
        return ok(s.return_line(line))

    @api(*SERVICE)
    def unfit(self, request, line_id: int):
        data = body(request)
        line = self.returns.decide_unfit(
            line_id, get_str(data, "refund").upper(), get_number(data, "amount", required=False),
            get_str(data, "outcome").upper(), request.user,
        )
        return ok(s.return_line(line))

    @api(*SERVICE)
    def refund(self, request, line_id: int):
        refund = self.returns.refund(line_id, request.user)
        return self._refund_response(refund, created=True)

    @api(*OPS)
    def approve_refund(self, request, refund_id: int):
        return self._refund_response(self.returns.approve_refund(refund_id, request.user))

    @api(*SERVICE)
    def retry_refund(self, request, refund_id: int):
        return self._refund_response(self.returns.retry_refund(refund_id, request.user))

    @api(*SERVICE)
    def repackage(self, request, line_id: int):
        return ok(s.return_line(self.returns.repackage(line_id, request.user)))

    @api(*SERVICE)
    def restock(self, request, line_id: int):
        line = self.returns.restock(line_id, get_str(body(request), "location_code"), request.user)
        return ok(s.return_line(line))

    @api(*SERVICE)
    def reprice_queue(self, request):
        return ok([{**s.return_line(rl), "return_no": rl.request.return_no} for rl in self.returns.reprice_queue()])

    @staticmethod
    def _refund_response(refund, created: bool = False):
        if refund.status == RefundStatus.FAILED:
            return ok({"error": "The payment provider did not accept the refund. Retry it later.",
                       "refund": s.refund(refund)}, status=502)
        return ok(s.refund(refund), status=201 if created else 200)
