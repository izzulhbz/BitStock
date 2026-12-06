from django.db import transaction

from ..errors import DomainError
from ..services import CatalogueService
from . import serializers as s
from .base import MANAGER, api, body, catalogue_query, get_int, get_list, get_number, get_str, ok, only, query_bool


class ProductViews:
    def __init__(self, catalogue: CatalogueService) -> None:
        self.catalogue = catalogue

    @api()
    def list(self, request):
        """GET /api/products/?q=&type=&brand=&spec.<key>=&category=&active= — search SKUs (FR-PC-05)."""
        skus = self.catalogue.browse(catalogue_query(request), request.GET.get("category") or None, query_bool(request, "active"))
        return ok([s.sku(item, with_stock=True) for item in skus])

    @api(MANAGER)
    def create(self, request):
        """POST /api/products/ — create a product of a type, optionally with its SKUs (all or nothing)."""
        data = body(request)
        specs = data.get("specs") or {}
        with transaction.atomic():
            product = self.catalogue.create_product(
                get_str(data, "name"),
                get_str(data, "type_slug"),
                get_str(data, "brand", required=False),
                get_str(data, "category"),
                specs,
                get_int(data, "warranty_months", required=False, default=0, min_value=0),
                get_str(data, "description", required=False, default=""),
            )
            for item in data.get("skus") or []:
                self._add_sku(product.pk, item)
        return ok(s.product(product), status=201)

    @api()
    def product_types(self, request):
        """GET /api/product-types/ — the category tree with each type's spec fields."""
        return ok(s.dto(self.catalogue.product_types()))

    @api(MANAGER)
    def create_type(self, request):
        """POST /api/product-types/ — {slug, name, parent_slug?, sort_order?, spec_fields: [{key, label, kind, unit, filterable}]}"""
        data = body(request)
        ptype = self.catalogue.create_type(
            get_str(data, "slug"),
            get_str(data, "name"),
            get_str(data, "parent_slug", required=False),
            get_list(data, "spec_fields", required=False) or [],
            get_int(data, "sort_order", required=False, default=0, min_value=0),
        )
        created = next(t for t in self.catalogue.product_types() if t.slug == ptype.slug)
        return ok(s.dto(created), status=201)

    @api()
    def brands(self, request):
        """GET /api/brands/"""
        return ok(self.catalogue.brands())

    @api(MANAGER)
    def create_brand(self, request):
        """POST /api/brands/ — {name}"""
        brand = self.catalogue.create_brand(get_str(body(request), "name"))
        return ok({"name": brand.name, "is_active": brand.is_active}, status=201)

    @api()
    def product_detail(self, request, product_id: int):
        return ok(s.product(self.catalogue.product(product_id)))

    @api(MANAGER)
    def edit_product(self, request, product_id: int):
        changes = only(body(request), {"name", "description", "category", "type_slug", "brand", "specs", "warranty_months"})
        return ok(s.product(self.catalogue.update_product(product_id, changes)))

    @api(MANAGER)
    def deactivate_product(self, request, product_id: int):
        self.catalogue.deactivate_product(product_id)
        return ok(s.product(self.catalogue.product(product_id)))

    @api(MANAGER)
    def add_sku(self, request, product_id: int):
        sku = self._add_sku(product_id, body(request))
        return ok(s.sku(sku), status=201)

    @api()
    def detail(self, request, code: str):
        """GET /api/skus/<code>/"""
        sku = self.catalogue.sku(code)
        data = s.sku(sku, with_stock=True)
        rule = sku.product.handling_rule()
        data["handling"] = {"pack_instructions": rule.pack_instructions(), "allowed_shipping_modes": rule.allowed_modes()}
        return ok(data)

    @api(MANAGER)
    def edit(self, request, code: str):
        """PATCH /api/skus/<code>/ — price, weight, variant, reorder point and quantity (FR-RR-01)."""
        changes = only(body(request), {"variant", "unit_weight_g", "unit_price", "reorder_point", "reorder_qty"})
        return ok(s.sku(self.catalogue.update_sku(code, changes)))

    @api(MANAGER)
    def deactivate(self, request, code: str):
        self.catalogue.deactivate_sku(code)
        return ok(s.sku(self.catalogue.sku(code)))

    def _add_sku(self, product_id: int, data: dict):
        if not isinstance(data, dict):
            raise DomainError("Each SKU must be a JSON object.")
        variant = data.get("variant") or {}
        if not isinstance(variant, dict):
            raise DomainError("'variant' must be an object, e.g. {\"colour\": \"black\"}.", field="variant")
        return self.catalogue.add_sku(
            product_id,
            code=get_str(data, "code"),
            variant=variant,
            unit_weight_g=get_int(data, "unit_weight_g", min_value=0),
            unit_price=get_number(data, "unit_price"),
            tracking=get_str(data, "tracking"),
            reorder_point=get_int(data, "reorder_point", required=False, default=0, min_value=0),
            reorder_qty=get_int(data, "reorder_qty", required=False, default=0, min_value=0),
        )
