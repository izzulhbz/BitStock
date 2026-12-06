"""F7 Stock reservation for the Orders module (Facade behind the contracts)."""
from django.db import transaction

from contracts import AllocationDTO, ReservationResult, StockReservation, StockReturn

from ..enums import AdjustmentReason, MovementType, TrackingMethod
from ..errors import Conflict, DomainError
from ..events import StockEventPublisher
from ..models import Allocation, BatchStock, Reservation, StockMovement, StockUnit, validate_location_code
from ..repositories import MovementLog, StockRepository


class ReservationService(StockReservation, StockReturn):
    def __init__(self, stock: StockRepository, log: MovementLog, events: StockEventPublisher) -> None:
        self._stock = stock
        self._log = log
        self._events = events

    # ---- StockReservation
    def available(self, sku_code: str) -> int:
        return self._stock.sku(sku_code).available_qty()

    def reserve(self, order_line_ref: str, sku_code: str, qty: int) -> ReservationResult:
        if qty <= 0:
            raise DomainError("qty must be positive.", field="qty")
        if not order_line_ref:
            raise DomainError("order_line_ref is required.", field="order_line_ref")
        with transaction.atomic():
            units = self._stock.units_for_update(sku_code)  # locks the SKU row first
            sku = self._stock.sku(sku_code)
            if not sku.is_sellable:
                raise Conflict(f"SKU {sku.code} is inactive and cannot be reserved.")
            if self._stock.find_reservation(order_line_ref):
                raise Conflict(f"Order line '{order_line_ref}' already has a reservation.")

            available = sum(u.available_qty() for u in units)
            if available < qty:
                # FR-SR-02: all or nothing, and tell the caller the shortfall.
                return ReservationResult(ok=False, shortfall=qty - available)

            reservation = Reservation(order_line_ref=order_line_ref, sku=sku, qty=qty)
            self._stock.save(reservation)
            for unit, take in self._allocate_oldest_first(units, qty):
                unit.reserve(take)
                self._stock.save(unit)
                self._stock.save(Allocation(reservation=reservation, stock_unit=unit, qty=take))
                self._log.append(
                    StockMovement(
                        sku=sku,
                        stock_unit=unit,
                        qty_change=-take,
                        type=MovementType.RESERVE,
                        location_code=unit.location_code,
                        note=f"order line {order_line_ref}",
                    )
                )

            remaining = available - qty
            if remaining == 0:
                self._events.publish_out_of_stock(sku.code)
            if remaining <= sku.reorder_point:
                self._events.publish_low_stock(sku.code)
        return ReservationResult(ok=True, shortfall=0)

    def release(self, order_line_ref: str) -> None:
        with transaction.atomic():
            reservation = self._stock.get_reservation(order_line_ref, for_update=True)
            sku = self._stock.sku(reservation.sku.code, for_update=True)
            available_before = sku.available_qty()
            reservation.release()
            for allocation in reservation.allocations.all():
                unit = self._stock.get_unit(allocation.stock_unit_id, for_update=True)
                unit.release(allocation.qty)
                self._stock.save(unit)
                self._log.append(
                    StockMovement(
                        sku=sku,
                        stock_unit=unit,
                        qty_change=allocation.qty,
                        type=MovementType.RELEASE,
                        location_code=unit.location_code,
                        note=f"order line {order_line_ref}",
                    )
                )
            self._stock.save(reservation)
            if available_before == 0:
                self._events.publish_back_in_stock(sku.code)

    def commit(self, order_line_ref: str) -> None:
        with transaction.atomic():
            reservation = self._stock.get_reservation(order_line_ref, for_update=True)
            reservation.commit()
            for allocation in reservation.allocations.all():
                unit = self._stock.get_unit(allocation.stock_unit_id, for_update=True)
                unit.ship(allocation.qty)
                self._stock.save(unit)
                self._log.append(
                    StockMovement(
                        sku=reservation.sku,
                        stock_unit=unit,
                        qty_change=-allocation.qty,
                        type=MovementType.SHIP,
                        location_code=unit.location_code,
                        note=f"order line {order_line_ref}",
                    )
                )
            self._stock.save(reservation)

    def allocations(self, order_line_ref: str) -> list[AllocationDTO]:
        reservation = self._stock.get_reservation(order_line_ref)
        result = []
        for allocation in reservation.allocations.select_related("stock_unit"):
            unit = allocation.stock_unit.leaf()
            result.append(
                AllocationDTO(
                    unit_ref=unit.unit_ref,
                    location_code=unit.location_code,
                    qty=allocation.qty,
                    serial_no=getattr(unit, "serial_no", None),
                )
            )
        return sorted(result, key=lambda a: (a.location_code, a.unit_ref))

    # ---- StockReturn (FR-SR-06)
    def restock(self, unit_ref: str, location_code: str, qty: int = 1) -> StockUnit:
        location_code = validate_location_code(location_code)
        if qty <= 0:
            raise DomainError("qty must be positive.", field="qty")
        with transaction.atomic():
            unit = self._stock.get_unit(unit_ref, for_update=True)
            sku = unit.sku
            available_before = sku.available_qty()
            if sku.tracking == TrackingMethod.SERIAL:
                unit.add(qty)
                unit.location_code = location_code
                target = unit
            elif unit.location_code == location_code:
                unit.add(qty)
                target = unit
            else:  # returned items go to a different bin: keep the batch number and age
                target = BatchStock(
                    sku=sku,
                    location_code=location_code,
                    batch_no=unit.batch_no,
                    received_on=unit.received_on,
                    qty_on_hand=qty,
                )
            self._stock.save(target)
            self._log.append(
                StockMovement(
                    sku=sku,
                    stock_unit=target,
                    qty_change=qty,
                    type=MovementType.RETURN,
                    location_code=location_code,
                    note="customer return restocked",
                )
            )
            if available_before == 0:
                self._events.publish_back_in_stock(sku.code)
        return target

    def write_off(self, unit_ref: str, reason: str, qty: int = 1) -> StockUnit:
        if reason not in AdjustmentReason.values:
            raise DomainError(f"reason must be one of {AdjustmentReason.values}.", field="reason")
        if qty <= 0:
            raise DomainError("qty must be positive.", field="qty")
        with transaction.atomic():
            unit = self._stock.get_unit(unit_ref, for_update=True)
            if unit.sku.tracking == TrackingMethod.SERIAL:
                unit.write_off(qty)
                self._stock.save(unit)
            # A returned batch item was already shipped, so stock does not change; only the audit log does.
            self._log.append(
                StockMovement(
                    sku=unit.sku,
                    stock_unit=unit,
                    qty_change=0,
                    type=MovementType.RETURN,
                    reason=reason,
                    location_code=unit.location_code,
                    note=f"customer return of {qty} written off",
                )
            )
        return unit

    # ---- private
    @staticmethod
    def _allocate_oldest_first(units: list[StockUnit], qty: int) -> list[tuple[StockUnit, int]]:
        """FR-SR-03 / BR-03: take from the oldest-received units first."""
        picked, remaining = [], qty
        for unit in sorted(units, key=lambda u: (u.received_on, u.pk)):
            take = min(unit.available_qty(), remaining)
            if take:
                picked.append((unit, take))
                remaining -= take
            if remaining == 0:
                break
        return picked
