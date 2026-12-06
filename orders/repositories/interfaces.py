"""Repository interfaces. Services depend on these, not on the ORM (Dependency Inversion)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from django.db import models

from ..models import (
    Address,
    Basket,
    BasketLine,
    Customer,
    DeliveryRate,
    NotificationPreference,
    NotificationRecord,
    Order,
    OrderLine,
    Parcel,
    PickLine,
    PickList,
    Refund,
    ReturnLine,
    ReturnRequest,
)


class CustomerRepository(ABC):
    @abstractmethod
    def get(self, customer_id: str) -> Customer: ...

    @abstractmethod
    def for_user(self, user) -> Customer | None: ...

    @abstractmethod
    def find(self, text: str) -> list[Customer]: ...

    @abstractmethod
    def email_taken(self, email: str, exclude: Customer | None = None) -> bool: ...

    @abstractmethod
    def create_login(self, email: str, password: str):
        """Create the Django user a customer signs in with (role Customer)."""

    @abstractmethod
    def get_address(self, customer: Customer, address_id: int) -> Address: ...

    @abstractmethod
    def preferences(self, customer: Customer) -> NotificationPreference: ...

    @abstractmethod
    def save(self, obj: models.Model) -> None: ...

    @abstractmethod
    def delete(self, obj: models.Model) -> None: ...


class BasketRepository(ABC):
    @abstractmethod
    def basket_for(self, customer: Customer) -> Basket: ...

    @abstractmethod
    def line(self, basket: Basket, sku_code: str) -> BasketLine | None: ...

    @abstractmethod
    def save(self, obj: models.Model) -> None: ...

    @abstractmethod
    def delete(self, obj: models.Model) -> None: ...

    @abstractmethod
    def clear(self, basket: Basket) -> None: ...


class OrderRepository(ABC):
    @abstractmethod
    def get(self, order_no: str, for_update: bool = False) -> Order: ...

    @abstractmethod
    def list(self, customer: Customer | None = None, status: str | None = None, limit: int = 200) -> list[Order]: ...

    @abstractmethod
    def pick_queue(self) -> list[Order]:
        """Orders with reserved lines not yet on a pick list."""

    @abstractmethod
    def back_ordered(self, sku_code: str) -> list[OrderLine]:
        """Back-ordered lines for a SKU, oldest order first, locked for update."""

    @abstractmethod
    def open_orders(self) -> list[Order]: ...

    @abstractmethod
    def paid_between(self, start: datetime, end: datetime) -> list[Order]: ...

    @abstractmethod
    def count_by_status(self) -> dict[str, int]: ...

    @abstractmethod
    def get_pick_list(self, pick_list_id: int) -> PickList: ...

    @abstractmethod
    def get_pick_line(self, pick_line_id: int, for_update: bool = False) -> PickLine: ...

    @abstractmethod
    def pending_put_backs(self) -> list[PickLine]: ...

    @abstractmethod
    def get_parcel(self, parcel_id: int, for_update: bool = False) -> Parcel: ...

    @abstractmethod
    def parcel_by_tracking(self, tracking_no: str) -> Parcel: ...

    @abstractmethod
    def parcels_despatched_between(self, start: datetime, end: datetime) -> list[Parcel]: ...

    @abstractmethod
    def count_parcels(self, status: str) -> int: ...

    @abstractmethod
    def rates(self) -> list[DeliveryRate]: ...

    @abstractmethod
    def get_refund(self, refund_id: int, for_update: bool = False) -> Refund: ...

    @abstractmethod
    def record(self, order: Order, subject: str, from_status: str, to_status: str, actor=None, note: str = "",
               return_line: ReturnLine | None = None) -> None:
        """Append to the status history (FR-TR-07)."""

    @abstractmethod
    def save(self, obj: models.Model) -> None: ...

    @abstractmethod
    def delete(self, obj: models.Model) -> None: ...


class ReturnRepository(ABC):
    @abstractmethod
    def get(self, return_no: str) -> ReturnRequest: ...

    @abstractmethod
    def list(self, customer: Customer | None = None, stage: str | None = None) -> list[ReturnRequest]: ...

    @abstractmethod
    def get_line(self, line_id: int, for_update: bool = False) -> ReturnLine: ...

    @abstractmethod
    def returned_qty(self, order_line: OrderLine) -> int: ...

    @abstractmethod
    def received_serials(self, order_line: OrderLine) -> set[str]: ...

    @abstractmethod
    def lines(self, stage: str | None = None, outcome: str | None = None) -> list[ReturnLine]: ...

    @abstractmethod
    def issued_refunds(self) -> list[Refund]: ...

    @abstractmethod
    def save(self, obj: models.Model) -> None: ...


class NotificationLog(ABC):
    @abstractmethod
    def append(self, record: NotificationRecord) -> None: ...

    @abstractmethod
    def queued(self) -> list[NotificationRecord]: ...

    @abstractmethod
    def recent(self, customer: Customer | None = None, limit: int = 100) -> list[NotificationRecord]: ...
