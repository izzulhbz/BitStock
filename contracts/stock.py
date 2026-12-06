"""Abstract contracts the Orders module calls, and the listener it implements."""
from abc import ABC, abstractmethod

from .dtos import AllocationDTO, CatalogueQuery, ProductTypeDTO, ReservationResult, SkuDTO


class ProductCatalogue(ABC):
    @abstractmethod
    def get_sku(self, code: str) -> SkuDTO: ...

    @abstractmethod
    def search(self, query: CatalogueQuery) -> list[SkuDTO]:
        """Sellable SKUs that match the query, sorted by code."""

    @abstractmethod
    def product_types(self) -> list[ProductTypeDTO]:
        """Every product type, parents before their children."""

    @abstractmethod
    def brands(self) -> list[str]:
        """Names of the active brands, sorted."""


class StockReservation(ABC):
    @abstractmethod
    def available(self, sku_code: str) -> int: ...

    @abstractmethod
    def reserve(self, order_line_ref: str, sku_code: str, qty: int) -> ReservationResult: ...

    @abstractmethod
    def release(self, order_line_ref: str) -> None: ...

    @abstractmethod
    def commit(self, order_line_ref: str) -> None: ...

    @abstractmethod
    def allocations(self, order_line_ref: str) -> list[AllocationDTO]:
        """The units held for an order line, sorted by location code (for pick lists and returns)."""


class StockReturn(ABC):
    @abstractmethod
    def restock(self, unit_ref: str, location_code: str, qty: int = 1) -> None: ...

    @abstractmethod
    def write_off(self, unit_ref: str, reason: str, qty: int = 1) -> None: ...


class StockEventListener(ABC):
    @abstractmethod
    def on_low_stock(self, sku_code: str) -> None: ...

    @abstractmethod
    def on_out_of_stock(self, sku_code: str) -> None: ...

    @abstractmethod
    def on_back_in_stock(self, sku_code: str) -> None: ...
