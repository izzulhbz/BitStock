from ..enums import POStatus
from ..errors import DomainError
from ..services import RestockService
from . import serializers as s
from .base import MANAGER, api, body, get_int, get_list, get_str, ok


class PurchaseOrderViews:
    def __init__(self, restock: RestockService) -> None:
        self.restock = restock

    @api()
    def list(self, request):
        """GET /api/purchase-orders/?status="""
        status = request.GET.get("status") or None
        if status and status not in POStatus.values:
            raise DomainError(f"status must be one of {POStatus.values}.", field="status")
        return ok([s.purchase_order(po) for po in self.restock.list(status)])

    @api()
    def detail(self, request, po_id: int):
        return ok(s.purchase_order(self.restock.get(po_id)))

    @api()
    def low_stock(self, request):
        """GET /api/purchase-orders/low-stock/ (FR-RR-02)."""
        return ok(self.restock.low_stock())

    @api()
    def supplier_options(self, request, code: str):
        """GET /api/skus/<code>/suppliers/ — who can restock the SKU, with the strategy's pick marked (FR-RR-04)."""
        options = self.restock.supplier_options(code)
        best = self.restock.recommend(options)
        return ok([s.supplier_option(o, recommended=o is best) for o in options])

    @api()
    def suggest(self, request):
        """POST /api/purchase-orders/suggest/ — {sku_code} (FR-RR-03)."""
        po = self.restock.suggest_po(get_str(body(request), "sku_code"), request.user)
        return ok(s.purchase_order(po), status=201)

    @api()
    def create(self, request):
        """POST /api/purchase-orders/ — {supplier_id, lines: [{sku_code, qty}]} (FR-RR-04)."""
        data = body(request)
        lines = get_list(data, "lines")
        if not all(isinstance(line, dict) for line in lines):
            raise DomainError("Each line must be an object like {\"sku_code\": \"SSD-990P-1TB\", \"qty\": 20}.")
        po = self.restock.create_po(get_int(data, "supplier_id"), lines, request.user)
        return ok(s.purchase_order(po), status=201)

    @api(MANAGER)
    def approve(self, request, po_id: int):
        return ok(s.purchase_order(self.restock.approve_po(po_id, request.user)))

    @api()
    def send(self, request, po_id: int):
        return ok(s.purchase_order(self.restock.send_po(po_id)))

    @api()
    def cancel(self, request, po_id: int):
        return ok(s.purchase_order(self.restock.cancel_po(po_id)))
