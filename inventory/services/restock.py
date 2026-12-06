"""F6 Low-stock alerts and purchase orders.

Supplier choice is a Strategy done with plain functions: any function that
takes the supplier options and returns one can be passed in as `select`.
"""
from __future__ import annotations

import logging
from typing import Callable

from django.db import transaction

from contracts import StockEventListener

from ..enums import TrustGroup
from ..errors import Conflict, DomainError
from ..models import PurchaseOrder, PurchaseOrderLine, Sku, SupplierSku
from ..repositories import ProductRepository, PurchaseOrderRepository, SupplierRepository

log = logging.getLogger("inventory.restock")

SupplierSelector = Callable[[list[SupplierSku]], SupplierSku]

TRUST_ORDER = {TrustGroup.QUICK_TURNAROUND: 0, TrustGroup.LONG_CREDIT: 1, TrustGroup.NEW_UNTESTED: 2}


def by_lead_time(options: list[SupplierSku]) -> SupplierSku:
    """Fastest delivery first; preferred supplier, then cheapest, break ties."""
    return min(options, key=lambda o: (o.supplier.lead_time_days, not o.is_preferred, o.unit_cost))


def by_trust_group(options: list[SupplierSku]) -> SupplierSku:
    """Preferred supplier first, then the most trusted group, then the shortest lead time."""
    return min(
        options,
        key=lambda o: (not o.is_preferred, TRUST_ORDER[o.supplier.trust_group], o.supplier.lead_time_days, o.unit_cost),
    )


class RestockService(StockEventListener):
    def __init__(
        self,
        orders: PurchaseOrderRepository,
        suppliers: SupplierRepository,
        products: ProductRepository,
        select: SupplierSelector = by_trust_group,
    ) -> None:
        self._orders = orders
        self._suppliers = suppliers
        self._products = products
        self._select = select

    # ---- queries
    def low_stock(self) -> list[dict]:
        rows = []
        for sku in self._products.sellable_skus():
            available = sku.available_qty()
            if available <= sku.reorder_point:
                on_order = sum(line.outstanding() for line in self._orders.open_lines(sku.code))
                rows.append(
                    {
                        "sku_code": sku.code,
                        "product": sku.product.name,
                        "available": available,
                        "reorder_point": sku.reorder_point,
                        "reorder_qty": sku.reorder_qty,
                        "on_order": on_order,
                    }
                )
        return rows

    def list(self, status: str | None = None) -> list[PurchaseOrder]:
        return self._orders.list(status)

    def get(self, po_id: int) -> PurchaseOrder:
        return self._orders.get(po_id)

    def supplier_options(self, sku_code: str) -> list[SupplierSku]:
        """Active suppliers that sell the SKU, fastest first, for a person choosing whom to restock from."""
        sku = self._products.get_sku(sku_code)
        options = self._suppliers.options_for(sku.code)
        return sorted(options, key=lambda o: (o.supplier.lead_time_days, o.unit_cost, o.supplier.name))

    def recommend(self, options: list[SupplierSku]) -> SupplierSku | None:
        """The option the supplier strategy would pick on its own (as suggest_po does)."""
        return self._select(options) if options else None

    # ---- commands
    def suggest_po(self, sku_code: str, user=None) -> PurchaseOrder:
        sku = self._products.get_sku(sku_code)
        if not sku.is_sellable:
            raise Conflict(f"SKU {sku.code} is inactive.")
        open_lines = self._orders.open_lines(sku.code)
        if open_lines:
            raise Conflict(f"{sku.code} is already on order.", purchase_orders=sorted({l.po_id for l in open_lines}))
        options = self._suppliers.options_for(sku.code)
        if not options:
            raise Conflict(f"No active supplier sells {sku.code}. Link one first.")
        choice = self._select(options)
        qty = sku.reorder_qty or max(sku.reorder_point, 1)
        return self._create(choice.supplier, [(sku, qty)], user)

    def create_po(self, supplier_id: int, lines: list[dict], user) -> PurchaseOrder:
        supplier = self._suppliers.get(supplier_id)
        if not supplier.is_active:
            # BR-01: buy only from suppliers on the trusted (active) list.
            raise Conflict(f"Supplier {supplier.name} is inactive.")
        if not lines:
            raise DomainError("A purchase order needs at least one line.", field="lines")
        resolved = []
        for line in lines:
            code, qty = line.get("sku_code"), line.get("qty")
            if not isinstance(qty, int) or qty <= 0:
                raise DomainError(f"Line for {code}: qty must be a positive integer.", field="lines")
            if self._suppliers.get_link(supplier.pk, code) is None:
                raise Conflict(f"{supplier.name} does not supply {code}. Link the SKU to the supplier first.")
            resolved.append((self._products.get_sku(code), qty))
        return self._create(supplier, resolved, user)

    def approve_po(self, po_id: int, manager) -> PurchaseOrder:
        with transaction.atomic():
            po = self._orders.get(po_id, for_update=True)
            po.approve(manager)
            self._orders.save(po)
        return po

    def send_po(self, po_id: int) -> PurchaseOrder:
        with transaction.atomic():
            po = self._orders.get(po_id, for_update=True)
            po.send()
            self._orders.save(po)
        return po

    def cancel_po(self, po_id: int) -> PurchaseOrder:
        with transaction.atomic():
            po = self._orders.get(po_id, for_update=True)
            if any(line.qty_received for line in po.lines.all()):
                raise Conflict(f"PO {po.pk} has received stock and cannot be cancelled.")
            po.cancel()
            self._orders.save(po)
        return po

    def _create(self, supplier, lines: list[tuple[Sku, int]], user) -> PurchaseOrder:
        with transaction.atomic():
            po = PurchaseOrder(supplier=supplier, created_by=user)
            self._orders.save(po)
            for sku, qty in lines:
                self._orders.save(PurchaseOrderLine(po=po, sku=sku, qty_ordered=qty))
        return po

    # ---- StockEventListener: raise a suggested PO automatically
    def on_low_stock(self, sku_code: str) -> None:
        try:
            po = self.suggest_po(sku_code)
            log.info("Suggested PO %s for low stock on %s", po.pk, sku_code)
        except DomainError as exc:  # already on order, or no supplier: nothing to do
            log.info("No PO suggested for %s: %s", sku_code, exc.message)

    def on_out_of_stock(self, sku_code: str) -> None:
        self.on_low_stock(sku_code)

    def on_back_in_stock(self, sku_code: str) -> None:
        pass
