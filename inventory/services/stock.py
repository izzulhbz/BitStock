"""F2 Stock tracking: per-SKU summary, unit listing and quarantine."""
from collections import defaultdict

from django.db import transaction

from ..dtos import LocationQty, StockSummary
from ..enums import StockStatus
from ..errors import DomainError
from ..models import StockMovement, StockUnit
from ..repositories import MovementLog, StockRepository


class StockService:
    def __init__(self, stock: StockRepository, log: MovementLog) -> None:
        self._stock = stock
        self._log = log

    def summary(self, sku_code: str) -> StockSummary:
        sku = self._stock.sku(sku_code)
        units = self._stock.units_for(sku_code)
        by_location: dict[str, int] = defaultdict(int)
        for unit in units:
            by_location[unit.location_code] += unit.on_hand()
        return StockSummary(
            sku_code=sku.code,
            on_hand=sum(u.on_hand() for u in units),
            reserved=sum(u.reserved_qty() for u in units),
            available=sum(u.available_qty() for u in units),
            quarantined=sum(u.on_hand() for u in units if u.status == StockStatus.QUARANTINED),
            reorder_point=sku.reorder_point,
            locations=[LocationQty(code, qty) for code, qty in sorted(by_location.items())],
        )

    def units_for(self, sku_code: str) -> list[StockUnit]:
        return self._stock.units_for(sku_code)

    def history(self, sku_code: str, limit: int = 200) -> list[StockMovement]:
        self._stock.sku(sku_code)  # 404 for an unknown SKU
        return self._log.history(sku_code, limit)

    def quarantine(self, unit_ref: str, reason: str, user) -> StockUnit:
        if not reason or not reason.strip():
            raise DomainError("A reason is required to quarantine stock.", field="reason")
        with transaction.atomic():
            unit = self._stock.get_unit(unit_ref, for_update=True)
            unit.quarantine()
            self._stock.save(unit)
        return unit
