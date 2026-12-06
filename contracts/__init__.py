"""Seams between the Inventory module and the Orders module.

Orders depends only on these abstract classes and DTOs, never on Inventory's
models or tables, so it can be built and tested against stubs.
"""
from .dtos import AllocationDTO, ReservationResult, SkuDTO
from .stock import ProductCatalogue, StockEventListener, StockReservation, StockReturn

__all__ = [
    "AllocationDTO",
    "ProductCatalogue",
    "ReservationResult",
    "SkuDTO",
    "StockEventListener",
    "StockReservation",
    "StockReturn",
]
