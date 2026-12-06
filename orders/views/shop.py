"""F2 Basket and checkout (online and in-store)."""
from common.errors import DomainError
from common.roles import CUSTOMER

from ..services import CheckoutService, CustomerService
from . import serializers as s
from .base import SALES, api, body, catalogue_query, get_bool, get_int, get_list, get_str, ok


class ShopViews:
    def __init__(self, checkout: CheckoutService, customers: CustomerService) -> None:
        self.checkout = checkout
        self.customers = customers

    @api(public=True)
    def search(self, request):
        """FR-OP-01: anyone may browse; only sellable SKUs, with available quantity.

        GET /api/shop/catalogue/?q=&type=&brand=&spec.<key>=a,b&category=
        """
        results = self.checkout.search(catalogue_query(request), request.GET.get("category"))
        return ok([{**s.dto(sku), "available": available} for sku, available in results])

    @api(public=True)
    def product_types(self, request):
        """GET /api/shop/product-types/ — the category tree, with the spec fields shoppers can filter by."""
        return ok(s.dto(self.checkout.product_types()))

    @api(public=True)
    def brands(self, request):
        """GET /api/shop/brands/"""
        return ok(self.checkout.brands())

    @api(CUSTOMER)
    def basket(self, request):
        customer = self.customers.for_user(request.user)
        return ok(s.dto(self.checkout.quote(customer, request.GET.get("delivery_method"))))

    @api(CUSTOMER)
    def add_line(self, request):
        data = body(request)
        customer = self.customers.for_user(request.user)
        self.checkout.add_to_basket(customer, get_str(data, "sku_code").upper(), get_int(data, "qty", min_value=1))
        return ok(s.dto(self.checkout.quote(customer)), status=201)

    @api(CUSTOMER)
    def set_line(self, request, sku_code: str):
        customer = self.customers.for_user(request.user)
        self.checkout.set_basket_qty(customer, sku_code.upper(), get_int(body(request), "qty", min_value=1))
        return ok(s.dto(self.checkout.quote(customer)))

    @api(CUSTOMER)
    def remove_line(self, request, sku_code: str):
        customer = self.customers.for_user(request.user)
        self.checkout.remove_from_basket(customer, sku_code.upper())
        return ok(s.dto(self.checkout.quote(customer)))

    @api(CUSTOMER)
    def checkout_order(self, request):
        """UC2: reserve, pay, confirm."""
        data = body(request)
        order = self.checkout.place_order(
            self.customers.for_user(request.user),
            get_str(data, "delivery_method"),
            get_int(data, "address_id"),
            get_str(data, "payment_token", required=False, default="tok_visa"),
            accept_back_order=get_bool(data, "accept_back_order"),
        )
        return ok(s.order(order, detail=True), status=201)

    @api(*SALES)
    def quote_in_store(self, request):
        data = body(request)
        items = self._items(data)
        return ok(s.dto(self.checkout.quote_items(items, get_str(data, "delivery_method", required=False))))

    @api(*SALES)
    def place_in_store(self, request):
        """UC3: Sales Staff place an order for a customer."""
        data = body(request)
        order = self.checkout.place_in_store(
            self.customers.get(get_str(data, "customer_id")),
            request.user,
            self._items(data),
            collect_now=get_bool(data, "collect_now"),
            method=get_str(data, "delivery_method", required=False),
            address_id=get_int(data, "address_id", required=False),
            token=get_str(data, "payment_token", required=False, default="tok_visa"),
        )
        return ok(s.order(order, detail=True), status=201)

    @staticmethod
    def _items(data: dict) -> list[tuple[str, int]]:
        items = []
        for item in get_list(data, "lines"):
            if not isinstance(item, dict):
                raise DomainError("Each line needs sku_code and qty.", field="lines")
            items.append((get_str(item, "sku_code").upper(), get_int(item, "qty", min_value=1)))
        return items
