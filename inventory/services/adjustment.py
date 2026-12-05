"""F4 Stock adjustments and cycle counts."""
from collections import defaultdict

from django.db import transaction

from ..enums import MANUAL_ADJUSTMENT_REASONS, AdjustmentReason, MovementType, TrackingMethod
from ..errors import Conflict, DomainError
from ..models import BatchStock, CountLine, CycleCount, StockMovement, StockUnit, validate_location_code
from ..repositories import MovementLog, StockRepository


class AdjustmentService:
    def __init__(self, stock: StockRepository, log: MovementLog) -> None:
        self._stock = stock
        self._log = log

    # ---- manual adjustment (FR-SA-01)
    def adjust(self, unit_ref: str, qty_change: int, reason: str, user) -> StockUnit:
        if reason not in MANUAL_ADJUSTMENT_REASONS:
            raise DomainError(
                "reason must be one of DAMAGED, LOST, FOUND or CORRECTION.",
                field="reason",
            )
        if not qty_change:
            raise DomainError("qty_change must not be zero.", field="qty_change")
        with transaction.atomic():
            unit = self._stock.get_unit(unit_ref, for_update=True)
            if qty_change < 0:
                unit.write_off(-qty_change)
            else:
                unit.add(qty_change)
            self._stock.save(unit)
            self._log.append(
                StockMovement(
                    sku=unit.sku,
                    stock_unit=unit,
                    qty_change=qty_change,
                    type=MovementType.ADJUSTMENT,
                    reason=reason,
                    user=user,
                    location_code=unit.location_code,
                )
            )
        return unit

    # ---- cycle counts (FR-SA-02, FR-SA-03)
    def count(self, count_id: int) -> CycleCount:
        return self._stock.get_count(count_id)

    def start_count(self, location_code: str, user) -> CycleCount:
        location_code = validate_location_code(location_code)
        with transaction.atomic():
            if self._stock.open_count_at(location_code):
                raise Conflict(f"Location {location_code} already has a count in progress.")
            count = CycleCount(location_code=location_code, counted_by=user)
            self._stock.save(count)
            totals: dict = defaultdict(int)
            skus = {}
            for unit in self._stock.units_at(location_code):
                totals[unit.sku_id] += unit.on_hand()
                skus[unit.sku_id] = unit.sku
            for sku_id, qty in totals.items():
                self._stock.save(CountLine(count=count, sku=skus[sku_id], system_qty=qty))
        return count

    def record(self, count_id: int, sku_code: str, counted_qty: int) -> CountLine:
        if counted_qty is None or counted_qty < 0:
            raise DomainError("counted_qty must be zero or more.", field="counted_qty")
        with transaction.atomic():
            count = self._stock.get_count(count_id, for_update=True)
            if count.status != "OPEN":
                raise Conflict(f"Cycle count {count.pk} is {count.status}; counts can only be recorded while OPEN.")
            sku = self._stock.sku(sku_code)
            line = count.lines.filter(sku=sku).first()
            if line is None:  # stock found that the system did not expect here
                line = CountLine(count=count, sku=sku, system_qty=0)
            line.counted_qty = counted_qty
            self._stock.save(line)
        return line

    def submit_count(self, count_id: int) -> CycleCount:
        with transaction.atomic():
            count = self._stock.get_count(count_id, for_update=True)
            count.submit()
            self._stock.save(count)
        return count

    def approve_count(self, count_id: int, manager) -> CycleCount:
        with transaction.atomic():
            count = self._stock.get_count(count_id, for_update=True)
            count.approve(manager)
            for line in count.lines.select_related("sku"):
                variance = line.variance()
                if variance:
                    self._post_variance(count, line, variance, manager)
            self._stock.save(count)
        return count

    def _post_variance(self, count: CycleCount, line: CountLine, variance: int, manager) -> None:
        sku = self._stock.sku(line.sku.code, for_update=True)
        units = self._stock.units_at(count.location_code, sku.code, for_update=True)
        changes: list[tuple[StockUnit, int]] = []

        if variance < 0:
            remaining = -variance
            for unit in units:  # oldest first
                free = unit.on_hand() - unit.reserved_qty()
                take = min(free, remaining)
                if take:
                    unit.write_off(take)
                    changes.append((unit, -take))
                    remaining -= take
                if not remaining:
                    break
            if remaining:
                raise Conflict(
                    f"{sku.code}: count shows {-variance} missing but only {-variance - remaining} "
                    "unreserved units are here. Release the reservations first."
                )
        elif sku.tracking == TrackingMethod.SERIAL:
            raise Conflict(
                f"{sku.code} is serial-tracked: receive the {variance} extra unit(s) with their serial numbers "
                "instead of posting a count surplus."
            )
        else:
            batches = [u for u in units if isinstance(u, BatchStock)]
            if batches:
                unit = batches[-1]  # newest batch at this location
                unit.add(variance)
            else:
                unit = BatchStock(
                    sku=sku, location_code=count.location_code, batch_no=f"COUNT-{count.pk}", qty_on_hand=variance
                )
            changes.append((unit, variance))

        for unit, change in changes:
            self._stock.save(unit)
            self._log.append(
                StockMovement(
                    sku=sku,
                    stock_unit=unit,
                    qty_change=change,
                    type=MovementType.ADJUSTMENT,
                    reason=AdjustmentReason.COUNT_VARIANCE,
                    user=manager,
                    location_code=count.location_code,
                    note=f"cycle count {count.pk}",
                )
            )
