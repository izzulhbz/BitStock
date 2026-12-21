"""Restocking, up to a draft purchase order.

There is deliberately no tool to approve, send or cancel one: a person does that on the Restock page.
"""
from dataclasses import asdict, dataclass
from typing import Annotated

from pydantic import Field

from common.roles import INVENTORY_MANAGER, WAREHOUSE_STAFF
from inventory.enums import POStatus
from inventory.services import RestockService

from ..caller import Caller
from ..registry import tool
from ..results import LowStockItem, PurchaseOrder, SupplierOption

INVENTORY_ROLES = (INVENTORY_MANAGER, WAREHOUSE_STAFF)


@dataclass(frozen=True)
class DraftLine:
    sku_code: str
    qty: Annotated[int, Field(ge=1)]


class RestockTools:
    def __init__(self, restock: RestockService, caller: Caller) -> None:
        self._restock = restock
        self._caller = caller

    @tool(*INVENTORY_ROLES, title="List low stock")
    def list_low_stock(self) -> list[LowStockItem]:
        """SKUs at or below their reorder point, with the usual reorder quantity and what is already on order."""
        return [LowStockItem(**row) for row in self._restock.low_stock()]

    @tool(*INVENTORY_ROLES, title="Compare suppliers for a SKU")
    def get_supplier_options(self, sku_code: str) -> list[SupplierOption]:
        """Active suppliers that sell a SKU, fastest first, with cost, lead time and trust group."""
        options = self._restock.supplier_options(sku_code)
        best = self._restock.recommend(options)
        return [SupplierOption.of(option, recommended=option is best) for option in options]

    @tool(*INVENTORY_ROLES, title="List purchase orders")
    def list_purchase_orders(self, status: POStatus | None = None) -> list[PurchaseOrder]:
        """Purchase orders, newest first, optionally with one status."""
        return [PurchaseOrder.of(po) for po in self._restock.list(status)]

    @tool(*INVENTORY_ROLES, title="Draft a purchase order", writes=True)
    def draft_purchase_order(
        self, supplier_id: int, lines: Annotated[list[DraftLine], Field(min_length=1)]
    ) -> PurchaseOrder:
        """Create a DRAFT purchase order to one supplier, for a person to review and send. Nothing is ordered yet.

        Check on_order in list_low_stock first: each call creates another draft. The supplier must sell every SKU.
        """
        po = self._restock.create_po(supplier_id, [asdict(line) for line in lines], self._caller.user())
        return PurchaseOrder.of(po)
