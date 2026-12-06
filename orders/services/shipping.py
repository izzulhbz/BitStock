"""F5 Shipping and courier handover."""
import logging
from datetime import date

from django.db import transaction
from django.utils import timezone

from common.errors import Conflict, DomainError, NotFound, UpstreamError
from contracts import StockReservation

from ..dtos import CourierOption, TrackingUpdate
from ..enums import LineStatus, OrderEventType, ParcelStatus, TRACKING_STATUSES
from ..events import OrderEventPublisher
from ..gateways import CourierGateway, CourierSelector
from ..models import Order, Parcel
from ..repositories import OrderRepository
from .order import OrderService

log = logging.getLogger("orders.shipping")


class ShippingService:
    def __init__(self, orders: OrderRepository, couriers: list[CourierGateway], select: CourierSelector,
                 stock: StockReservation, order_service: OrderService, events: OrderEventPublisher) -> None:
        self._orders = orders
        self._couriers = {c.code: c for c in couriers}
        self._select = select
        self._stock = stock
        self._order_service = order_service
        self._events = events

    def couriers(self) -> list[CourierGateway]:
        return list(self._couriers.values())

    def get_parcel(self, parcel_id: int) -> Parcel:
        return self._orders.get_parcel(parcel_id)

    def suggest_couriers(self, parcel_id: int) -> list[CourierOption]:
        """FR-SH-01: couriers that offer the method, take the weight and allow every handling category."""
        parcel = self._orders.get_parcel(parcel_id)
        method, categories = parcel.order.delivery_method, parcel.categories()
        options = [
            CourierOption(c.code, c.name, c.quote(parcel.weight_g, method))
            for c in self._couriers.values()
            if c.offers(method) and c.accepts(parcel.weight_g, categories)
        ]
        if not options:
            return []
        default = self._select(options)
        return sorted(
            (CourierOption(o.code, o.name, o.charge, o.code == default.code) for o in options),
            key=lambda o: (not o.is_default, o.charge, o.code),
        )

    def book(self, parcel_id: int, courier_code: str | None, user) -> Parcel:
        """FR-SH-02, FR-SH-03."""
        options = self.suggest_couriers(parcel_id)
        if not options:
            raise Conflict("No courier can take this parcel with its delivery method and handling rules.")
        if courier_code:
            chosen = next((o for o in options if o.code == courier_code.upper()), None)
            if chosen is None:
                raise Conflict(f"Courier {courier_code} cannot take this parcel. Choose one of {[o.code for o in options]}.",
                               field="courier_code")
        else:
            chosen = options[0]
        courier = self._couriers[chosen.code]
        parcel = self._orders.get_parcel(parcel_id)
        if parcel.status != ParcelStatus.PACKED:
            raise Conflict(f"Parcel {parcel.pk} is {parcel.status}; only a packed parcel can be booked.")
        try:
            booking = courier.book(parcel, f"parcel-{parcel.pk}-{courier.code}")
        except UpstreamError as exc:
            parcel.booking_error = f"{courier.code}: {exc.message}"[:255]
            self._orders.save(parcel)  # parcel stays Packed; staff retry or choose another courier
            raise
        with transaction.atomic():
            parcel = self._orders.get_parcel(parcel_id, for_update=True)
            parcel.book(courier.code, booking.tracking_no, booking.label_url)
            self._orders.save(parcel)
            self._orders.record(parcel.order, f"parcel {parcel.pk}", ParcelStatus.PACKED, ParcelStatus.BOOKED, user,
                                f"{courier.name} {booking.tracking_no}")
        return parcel

    def mark_collected(self, parcel_id: int, user) -> Parcel:
        """FR-SH-04: despatched; Inventory commits the reservations."""
        with transaction.atomic():
            parcel = self._orders.get_parcel(parcel_id, for_update=True)
            parcel.collect()
            self._orders.save(parcel)
            order = self._orders.get(parcel.order.order_no, for_update=True)
            self._orders.record(order, f"parcel {parcel.pk}", ParcelStatus.BOOKED, ParcelStatus.DESPATCHED, user)
            for item in parcel.items.all():
                line = self._order_service.line_of(order, item.order_line.line_no)
                self._stock.commit(line.ref())
                self._order_service.set_line_status(order, line, LineStatus.DESPATCHED, user, f"parcel {parcel.pk}")
            self._order_service.refresh(order, user)
            self._events.publish(OrderEventType.DESPATCHED, order,
                                 f"Parcel {parcel.pk} left with {parcel.courier_code}, tracking {parcel.tracking_no}.")
        return parcel

    def apply_tracking(self, update: TrackingUpdate, user=None) -> Parcel:
        """FR-SH-05, FR-SH-06."""
        if update.status not in TRACKING_STATUSES:
            raise DomainError(f"status must be one of {list(TRACKING_STATUSES)}.", field="status")
        with transaction.atomic():
            parcel = self._orders.parcel_by_tracking(update.tracking_no)
            before = parcel.status
            parcel.apply(update.status, update.at)
            self._orders.save(parcel)
            order = self._orders.get(parcel.order.order_no, for_update=True)
            self._orders.record(order, f"parcel {parcel.pk}", before, parcel.status, user, f"tracking {update.tracking_no}")
            if update.status == ParcelStatus.DELIVERED:
                for item in parcel.items.all():
                    line = self._order_service.line_of(order, item.order_line.line_no)
                    line.delivered_at = update.at
                    self._order_service.set_line_status(order, line, LineStatus.DELIVERED, user, f"parcel {parcel.pk}")
            self._order_service.refresh(order, user)
            event = {
                ParcelStatus.OUT_FOR_DELIVERY: OrderEventType.OUT_FOR_DELIVERY,
                ParcelStatus.DELIVERED: OrderEventType.DELIVERED,
                ParcelStatus.FAILED: OrderEventType.DELAYED,
            }.get(update.status)
            if event:
                self._events.publish(event, order, f"Parcel {parcel.pk}: {parcel.get_status_display()}.")
        return parcel

    def flag_late(self, today: date | None = None) -> list[Order]:
        """FR-SH-07: flag each late order once and tell the customer."""
        today = today or timezone.localdate()
        flagged = []
        with transaction.atomic():
            for order in self._orders.open_orders():
                if order.is_late(today) and order.late_flagged_at is None:
                    order.late_flagged_at = timezone.now()
                    self._orders.save(order)
                    self._events.publish(OrderEventType.DELAYED, order, f"Was due {order.promised_date():%d %b %Y}.")
                    flagged.append(order)
        return flagged

    def set_outage(self, courier_code: str, down: bool):
        """Simulate a courier outage (try FR-SH-03 from Postman)."""
        courier = self._couriers.get((courier_code or "").upper())
        if courier is None:
            raise NotFound(f"No courier '{courier_code}'. Couriers: {sorted(self._couriers)}.")
        courier.down = down
        log.warning("Courier %s marked %s", courier.code, "down" if down else "up")
        return courier
