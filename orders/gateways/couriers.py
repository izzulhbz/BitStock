"""Courier port, one adapter per courier (Adapter pattern), and the selection strategy.

The adapters are simulated until real courier sandboxes are chosen: they price
and book locally and hand out tracking numbers. Tracking updates arrive through
POST /api/tracking/, which stands in for each courier's webhook.
"""
import logging
from abc import ABC, abstractmethod
from collections.abc import Callable
from decimal import Decimal

from common.errors import UpstreamError

from ..dtos import Booking, CourierOption
from ..enums import DeliveryMethod
from ..pricing import money

log = logging.getLogger("orders.couriers")


class CourierGateway(ABC):
    code: str
    name: str

    @abstractmethod
    def offers(self, method: str) -> bool: ...

    @abstractmethod
    def accepts(self, weight_g: int, categories: set[str]) -> bool: ...

    @abstractmethod
    def quote(self, weight_g: int, method: str) -> Decimal: ...

    @abstractmethod
    def book(self, parcel, idempotency_key: str) -> Booking:
        """Tell the courier the parcel is ready for collection (FR-SH-02)."""


class SimulatedCourier(CourierGateway):
    methods: tuple[str, ...] = ()
    max_weight_g = 30000
    refused_categories: frozenset[str] = frozenset()
    base = Decimal("0")
    per_kg = Decimal("0")
    prefix = "XX"

    def __init__(self) -> None:
        self.down = False  # switched on through the courier outage endpoint to try FR-SH-03
        self._bookings: dict[str, Booking] = {}

    def offers(self, method: str) -> bool:
        return method in self.methods

    def accepts(self, weight_g: int, categories: set[str]) -> bool:
        return weight_g <= self.max_weight_g and not (categories & self.refused_categories)

    def quote(self, weight_g: int, method: str) -> Decimal:
        return money(self.base + self.per_kg * Decimal(weight_g) / 1000)

    def book(self, parcel, idempotency_key: str) -> Booking:
        if idempotency_key in self._bookings:  # NFR-SA-03: a retry never books twice
            return self._bookings[idempotency_key]
        if self.down:
            raise UpstreamError(f"{self.name} booking service is not responding.", courier=self.code)
        tracking_no = f"{self.prefix}{parcel.pk:09d}"
        booking = Booking(tracking_no=tracking_no, label_url=f"https://labels.example/{self.code.lower()}/{tracking_no}.pdf")
        self._bookings[idempotency_key] = booking
        log.info("%s booked parcel %s as %s", self.name, parcel.pk, tracking_no)
        return booking


class DhlAdapter(SimulatedCourier):
    """Air express: fast, but lithium batteries are refused on air freight."""

    code, name, prefix = "DHL", "DHL Express", "JD"
    methods = (DeliveryMethod.NEXT_DAY, DeliveryMethod.THREE_DAY)
    refused_categories = frozenset({"BATTERY"})
    base, per_kg = Decimal("9.00"), Decimal("1.20")


class ParcelforceAdapter(SimulatedCourier):
    """Road network: cheapest for slower deliveries, takes every category."""

    code, name, prefix = "PFW", "Parcelforce", "PF"
    methods = (DeliveryMethod.THREE_DAY, DeliveryMethod.ONE_WEEK)
    base, per_kg = Decimal("4.50"), Decimal("0.80")


class LocalVanAdapter(SimulatedCourier):
    """Local van: any method within Singapore, flat price, small parcels only."""

    code, name, prefix = "VAN", "Local van", "LV"
    methods = (DeliveryMethod.NEXT_DAY, DeliveryMethod.THREE_DAY, DeliveryMethod.ONE_WEEK)
    max_weight_g = 10000
    base = Decimal("7.00")


CourierSelector = Callable[[list[CourierOption]], CourierOption]


def cheapest(options: list[CourierOption]) -> CourierOption:
    """Default strategy: the lowest price, then the courier code for a stable choice."""
    return min(options, key=lambda o: (o.charge, o.code))
