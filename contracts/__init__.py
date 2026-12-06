"""Seams between the Inventory module and the Orders module.

Orders depends only on these abstract classes and DTOs, never on Inventory's
models or tables, so it can be built and tested against stubs.
"""
from .dtos import AllocationDTO, CatalogueQuery, ProductTypeDTO, ReservationResult, SkuDTO, SpecFieldDTO
from .stock import ProductCatalogue, StockEventListener, StockReservation, StockReturn

__all__ = [
    "AllocationDTO",
    "CatalogueQuery",
    "ProductCatalogue",
    "ProductTypeDTO",
    "ReservationResult",
    "SkuDTO",
    "SpecFieldDTO",
    "StockEventListener",
    "StockReservation",
    "StockReturn",
]
