from ..services import SupplierService
from . import serializers as s
from .base import MANAGER, api, body, get_int, get_number, get_str, ok, only, query_bool


class SupplierViews:
    def __init__(self, suppliers: SupplierService) -> None:
        self.suppliers = suppliers

    @api()
    def list(self, request):
        """GET /api/suppliers/?active="""
        return ok([s.supplier(x) for x in self.suppliers.list(query_bool(request, "active"))])

    @api(MANAGER)
    def create(self, request):
        data = body(request)
        supplier = self.suppliers.create(
            get_str(data, "name"),
            get_str(data, "contact_email"),
            get_int(data, "lead_time_days", min_value=0),
            get_str(data, "trust_group"),
        )
        return ok(s.supplier(supplier), status=201)

    @api()
    def detail(self, request, supplier_id: int):
        return ok(s.supplier(self.suppliers.get(supplier_id), with_skus=True))

    @api(MANAGER)
    def edit(self, request, supplier_id: int):
        changes = only(body(request), {"name", "contact_email", "lead_time_days", "trust_group"})
        return ok(s.supplier(self.suppliers.update(supplier_id, changes)))

    @api(MANAGER)
    def deactivate(self, request, supplier_id: int):
        self.suppliers.deactivate(supplier_id)
        return ok(s.supplier(self.suppliers.get(supplier_id)))

    @api(MANAGER)
    def reactivate(self, request, supplier_id: int):
        return ok(s.supplier(self.suppliers.reactivate(supplier_id)))

    @api(MANAGER)
    def delete(self, request, supplier_id: int):
        """DELETE /api/suppliers/<id>/ — only a supplier with no purchase orders."""
        self.suppliers.delete(supplier_id)
        return ok({"deleted": supplier_id})

    @api(MANAGER)
    def link_sku(self, request, supplier_id: int):
        """POST /api/suppliers/<id>/skus/ — {sku_code, unit_cost} (FR-SM-03)."""
        data = body(request)
        link = self.suppliers.link_sku(supplier_id, get_str(data, "sku_code"), get_number(data, "unit_cost"))
        return ok(s.supplier_sku(link), status=201)

    @api(MANAGER)
    def unlink_sku(self, request, supplier_id: int, code: str):
        """DELETE /api/suppliers/<id>/skus/<code>/ — stop buying the SKU from this supplier."""
        self.suppliers.unlink_sku(supplier_id, code)
        return ok({"supplier_id": supplier_id, "sku_code": code, "deleted": True})

    @api(MANAGER)
    def set_preferred(self, request, supplier_id: int, code: str):
        return ok(s.supplier_sku(self.suppliers.set_preferred(supplier_id, code)))
