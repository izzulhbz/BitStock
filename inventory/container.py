"""Composition root: builds each service once with its Django repositories.

This is the only place that knows which concrete classes are used, so tests or
the Orders module can swap any of them.
"""
from functools import cache

from .events import RecentEventsListener, StockEventPublisher
from .repositories import (
    DjangoMovementLog,
    DjangoProductRepository,
    DjangoPurchaseOrderRepository,
    DjangoStockRepository,
    DjangoSupplierRepository,
)
from .services import (
    AdjustmentService,
    CatalogueService,
    ReceivingService,
    ReportService,
    ReservationService,
    RestockService,
    StockService,
    SupplierService,
    by_trust_group,
)

products_repo = DjangoProductRepository()
stock_repo = DjangoStockRepository()
supplier_repo = DjangoSupplierRepository()
po_repo = DjangoPurchaseOrderRepository()
movement_log = DjangoMovementLog()


@cache
def orders_listener() -> RecentEventsListener:
    """Stands in for the Orders module until Module 1 is built."""
    return RecentEventsListener()


@cache
def restock() -> RestockService:
    return RestockService(po_repo, supplier_repo, products_repo, select=by_trust_group)


@cache
def publisher() -> StockEventPublisher:
    events = StockEventPublisher()
    events.subscribe(restock())
    events.subscribe(orders_listener())
    return events


@cache
def catalogue() -> CatalogueService:
    return CatalogueService(products_repo, stock_repo)


@cache
def stock() -> StockService:
    return StockService(stock_repo, movement_log)


@cache
def receiving() -> ReceivingService:
    return ReceivingService(po_repo, stock_repo, movement_log, publisher())


@cache
def adjustments() -> AdjustmentService:
    return AdjustmentService(stock_repo, movement_log)


@cache
def suppliers() -> SupplierService:
    return SupplierService(supplier_repo)


@cache
def reservations() -> ReservationService:
    return ReservationService(stock_repo, movement_log, publisher())


@cache
def reports() -> ReportService:
    return ReportService(stock_repo, movement_log, po_repo, products_repo)
