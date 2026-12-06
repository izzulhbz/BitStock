"""F3 Inbound receiving and putaway, plus moves between locations."""
from datetime import date

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from ..enums import MovementType, POStatus, TrackingMethod
from ..errors import Conflict, DomainError
from ..events import StockEventPublisher
from ..models import BatchStock, SerialisedStock, StockMovement, StockUnit, validate_location_code
from ..repositories import MovementLog, PurchaseOrderRepository, StockRepository


class ReceivingService:
    def __init__(
        self,
        orders: PurchaseOrderRepository,
        stock: StockRepository,
        log: MovementLog,
        events: StockEventPublisher,
    ) -> None:
        self._orders = orders
        self._stock = stock
        self._log = log
        self._events = events

    def receive(
        self,
        po_id: int,
        po_line_id: int,
        qty: int,
        location_code: str | None,
        user,
        batch_no: str | None = None,
        serials: list[str] | None = None,
        received_on: date | None = None,
        allow_over: bool = False,
    ) -> list[StockUnit]:
        with transaction.atomic():
            po = self._orders.get(po_id, for_update=True)
            if po.status not in (POStatus.SENT, POStatus.PARTIALLY_RECEIVED):
                raise Conflict(f"PO {po.pk} is {po.status}; stock can only be received against a SENT order.")
            line = self._orders.get_line(po_line_id, for_update=True)
            if line.po_id != po.pk:
                raise DomainError(f"Line {po_line_id} does not belong to PO {po.pk}.", field="line_id")
            sku = self._stock.sku(line.sku.code, for_update=True)
            available_before = sku.available_qty()
            # All stock is kept in the one warehouse unless a location is given.
            location_code = validate_location_code(location_code or settings.INVENTORY_WAREHOUSE_LOCATION)

            first_no = line.qty_received + 1
            line.receive(qty, allow_over)
            if sku.tracking == TrackingMethod.BATCH and not (batch_no and str(batch_no).strip()) and not serials:
                batch_no = f"PO{po.pk}-{timezone.localdate():%Y%m%d}"
            elif sku.tracking == TrackingMethod.SERIAL and not serials:
                # Warehouse-assigned unit numbers: one per item, unique per PO line.
                serials = [f"{sku.code}-PO{po.pk}-{line.pk}-{n:04d}" for n in range(first_no, first_no + qty)]
            units = self._create_units(sku, qty, location_code, batch_no, serials, received_on)
            for unit in units:
                self._log.append(
                    StockMovement(
                        sku=sku,
                        stock_unit=unit,
                        qty_change=unit.on_hand(),
                        type=MovementType.RECEIPT,
                        user=user,
                        location_code=location_code,
                        note=f"PO {po.pk} line {line.pk}",
                    )
                )
            self._orders.save(line)
            po.update_receipt_status()
            self._orders.save(po)

            if available_before == 0:
                self._events.publish_back_in_stock(sku.code)
        return units

    def _create_units(self, sku, qty, location_code, batch_no, serials, received_on) -> list[StockUnit]:
        extra = {"received_on": received_on} if received_on else {}
        if sku.tracking == TrackingMethod.BATCH:
            if serials:
                raise DomainError(f"{sku.code} is batch-tracked; send batch_no, not serials.", field="serials")
            if not batch_no or not str(batch_no).strip():
                raise DomainError(f"{sku.code} is batch-tracked; batch_no is required.", field="batch_no")
            unit = BatchStock(
                sku=sku, location_code=location_code, batch_no=str(batch_no).strip(), qty_on_hand=qty, **extra
            )
            self._stock.save(unit)
            return [unit]

        serials = [str(s).strip() for s in (serials or []) if str(s).strip()]
        if len(serials) != qty:
            raise DomainError(
                f"{sku.code} is serial-tracked; send exactly {qty} serial numbers (got {len(serials)}).",
                field="serials",
            )
        if len(set(serials)) != len(serials):
            raise DomainError("Serial numbers in one receipt must be unique.", field="serials")
        existing = self._stock.existing_serials(serials)
        if existing:
            raise Conflict("Some serial numbers are already in stock.", serials=existing)
        units = []
        for serial in serials:
            unit = SerialisedStock(sku=sku, location_code=location_code, serial_no=serial, **extra)
            self._stock.save(unit)
            units.append(unit)
        return units

    def move(self, unit_ref: str, to_location_code: str, user) -> StockUnit:
        to_location_code = validate_location_code(to_location_code)
        with transaction.atomic():
            unit = self._stock.get_unit(unit_ref, for_update=True)
            from_location = unit.location_code
            if from_location == to_location_code:
                raise DomainError(f"Unit {unit.pk} is already at {to_location_code}.")
            unit.move_to(to_location_code)
            self._stock.save(unit)
            self._log.append(
                StockMovement(
                    sku=unit.sku,
                    stock_unit=unit,
                    qty_change=unit.on_hand(),
                    type=MovementType.MOVE,
                    user=user,
                    location_code=to_location_code,
                    note=f"from {from_location}",
                )
            )
        return unit
