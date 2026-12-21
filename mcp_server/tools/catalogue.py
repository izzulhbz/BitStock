"""Finding products and checking their stock."""
from typing import Annotated

from pydantic import Field

from common.roles import INVENTORY_MANAGER, STAFF_ROLES, WAREHOUSE_STAFF
from contracts import CatalogueQuery, ProductCatalogue, StockReservation
from inventory.services import StockService

from ..registry import tool
from ..results import CatalogueItem, CataloguePage, StockLevel


class CatalogueTools:
    def __init__(self, catalogue: ProductCatalogue, reservations: StockReservation, stock: StockService) -> None:
        self._catalogue = catalogue
        self._reservations = reservations
        self._stock = stock

    @tool(*STAFF_ROLES, title="Search the catalogue")
    def search_catalogue(
        self,
        text: Annotated[str, Field(description="Words that must all appear in the SKU code, name, brand or type")] = "",
        product_type: Annotated[
            str | None, Field(description="Type slug, e.g. graphics-cards; includes the types below it")
        ] = None,
        brand: str | None = None,
        specs: Annotated[
            dict[str, list[str]] | None, Field(description='Wanted spec values, e.g. {"vram_gb": ["12", "16"]}')
        ] = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 20,
    ) -> CataloguePage:
        """Find products on sale, with their price, specs and the quantity available now. Empty filters match everything."""
        found = self._catalogue.search(CatalogueQuery(text.strip(), product_type, brand, specs or {}))
        items = [CatalogueItem.of(sku, self._reservations.available(sku.code)) for sku in found[:limit]]
        return CataloguePage(total_matches=len(found), items=items)

    @tool(INVENTORY_MANAGER, WAREHOUSE_STAFF, title="Check a SKU's stock")
    def get_stock(self, sku_code: str) -> StockLevel:
        """How many units of one SKU are on hand, reserved for orders, available and quarantined."""
        return StockLevel.of(self._stock.summary(sku_code))
