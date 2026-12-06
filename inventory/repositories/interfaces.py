"""Repository interfaces. Services depend on these, not on the ORM (Dependency Inversion)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, datetime

from django.db import models

from contracts import CatalogueQuery

from ..models import (
    Brand,
    CycleCount,
    Product,
    ProductType,
    PurchaseOrder,
    PurchaseOrderLine,
    Reservation,
    Sku,
    StockMovement,
    StockUnit,
    Supplier,
    SupplierSku,
)


class ProductRepository(ABC):
    @abstractmethod
    def get_product(self, product_id: int) -> Product: ...

    @abstractmethod
    def get_sku(self, code: str) -> Sku: ...

    @abstractmethod
    def sku_exists(self, code: str) -> bool: ...

    @abstractmethod
    def search(self, query: CatalogueQuery, category: str | None = None, active: bool | None = None) -> list[Sku]:
        """SKUs matching the query (text, type and its subtypes, brand, spec values), sorted by code."""

    @abstractmethod
    def get_type(self, slug: str) -> ProductType: ...

    @abstractmethod
    def types(self) -> list[ProductType]:
        """Every product type, parents before their children."""

    @abstractmethod
    def get_brand(self, name: str) -> Brand:
        """The brand with this name, ignoring case."""

    @abstractmethod
    def brands(self) -> list[Brand]: ...

    @abstractmethod
    def sellable_skus(self) -> list[Sku]: ...

    @abstractmethod
    def save(self, obj: models.Model) -> None: ...


class StockRepository(ABC):
    @abstractmethod
    def sku(self, code: str, for_update: bool = False) -> Sku: ...

    @abstractmethod
    def units_for_update(self, sku_code: str) -> list[StockUnit]:
        """Lock the SKU and return its AVAILABLE units (leaf classes)."""

    @abstractmethod
    def units_for(self, sku_code: str) -> list[StockUnit]: ...

    @abstractmethod
    def units_at(self, location_code: str, sku_code: str | None = None, for_update: bool = False) -> list[StockUnit]: ...

    @abstractmethod
    def units_on_hand(self) -> list[StockUnit]: ...

    @abstractmethod
    def get_unit(self, unit_ref: str, for_update: bool = False) -> StockUnit: ...

    @abstractmethod
    def existing_serials(self, serials: list[str]) -> list[str]: ...

    @abstractmethod
    def find_reservation(self, order_line_ref: str) -> Reservation | None: ...

    @abstractmethod
    def get_reservation(self, order_line_ref: str, for_update: bool = False) -> Reservation: ...

    @abstractmethod
    def has_open_reservations(self, sku_codes: list[str]) -> bool: ...

    @abstractmethod
    def get_count(self, count_id: int, for_update: bool = False) -> CycleCount: ...

    @abstractmethod
    def open_count_at(self, location_code: str) -> CycleCount | None: ...

    @abstractmethod
    def save(self, obj: models.Model) -> None: ...


class SupplierRepository(ABC):
    @abstractmethod
    def get(self, supplier_id: int) -> Supplier: ...

    @abstractmethod
    def list(self, active: bool | None = None) -> list[Supplier]: ...

    @abstractmethod
    def get_sku(self, code: str) -> Sku: ...

    @abstractmethod
    def options_for(self, sku_code: str) -> list[SupplierSku]:
        """Links from active suppliers that sell this SKU."""

    @abstractmethod
    def get_link(self, supplier_id: int, sku_code: str) -> SupplierSku | None: ...

    @abstractmethod
    def clear_preferred(self, sku_code: str) -> None:
        """Unset the preferred flag on every supplier link for this SKU."""

    @abstractmethod
    def name_taken(self, name: str, exclude_id: int | None = None) -> bool: ...

    @abstractmethod
    def order_count(self, supplier_id: int) -> int:
        """Purchase orders ever raised to this supplier."""

    @abstractmethod
    def save(self, obj: models.Model) -> None: ...

    @abstractmethod
    def delete(self, obj: models.Model) -> None: ...


class PurchaseOrderRepository(ABC):
    @abstractmethod
    def get(self, po_id: int, for_update: bool = False) -> PurchaseOrder: ...

    @abstractmethod
    def list(self, status: str | None = None) -> list[PurchaseOrder]: ...

    @abstractmethod
    def get_line(self, line_id: int, for_update: bool = False) -> PurchaseOrderLine: ...

    @abstractmethod
    def open_lines(self, sku_code: str) -> list[PurchaseOrderLine]: ...

    @abstractmethod
    def open_orders(self) -> list[PurchaseOrder]: ...

    @abstractmethod
    def received_since(self, since: date) -> list[PurchaseOrder]: ...

    @abstractmethod
    def save(self, obj: models.Model) -> None: ...


class MovementLog(ABC):
    @abstractmethod
    def append(self, movement: StockMovement) -> None: ...

    @abstractmethod
    def history(self, sku_code: str, limit: int = 200) -> list[StockMovement]: ...

    @abstractmethod
    def last_out_dates(self) -> dict[int, datetime]:
        """Most recent SHIP movement per SKU id."""
