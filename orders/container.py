"""Composition root for the Orders module.

The only place that knows the concrete classes: Django repositories, the fake
payment gateway, the courier adapters, the notifiers, and Inventory's
implementation of the contracts. Adding a courier means adding an adapter to
couriers() and nothing else (NFR maintainability).
"""
from decimal import Decimal
from functools import cache

from django.conf import settings

from inventory import container as inventory

from .events import OrderEventPublisher
from .gateways import (
    DhlAdapter,
    EmailNotifier,
    FakePaymentGateway,
    LocalVanAdapter,
    ParcelforceAdapter,
    SmsNotifier,
    cheapest,
)
from .repositories import (
    DjangoBasketRepository,
    DjangoCustomerRepository,
    DjangoNotificationLog,
    DjangoOrderRepository,
    DjangoReturnRepository,
)
from .services import (
    CheckoutService,
    CustomerService,
    FulfilmentService,
    NotificationService,
    OrderReportService,
    OrderService,
    RefundIssuer,
    ReturnsService,
    ShippingService,
)

customer_repo = DjangoCustomerRepository()
basket_repo = DjangoBasketRepository()
order_repo = DjangoOrderRepository()
return_repo = DjangoReturnRepository()
notification_log = DjangoNotificationLog()


# ---- outward ports
@cache
def payments() -> FakePaymentGateway:
    return FakePaymentGateway()


@cache
def couriers() -> list:
    return [DhlAdapter(), ParcelforceAdapter(), LocalVanAdapter()]


@cache
def notifiers() -> list:
    return [EmailNotifier(), SmsNotifier()]


# ---- Inventory's side of the contracts
def catalogue():
    return inventory.catalogue()


def stock():
    return inventory.reservations()  # implements StockReservation and StockReturn


# ---- services
@cache
def notifications() -> NotificationService:
    return NotificationService(customer_repo, notifiers(), notification_log)


@cache
def events() -> OrderEventPublisher:
    publisher = OrderEventPublisher()
    publisher.subscribe(notifications())
    return publisher


@cache
def refunds() -> RefundIssuer:
    return RefundIssuer(order_repo, payments(), events(), Decimal(str(settings.ORDERS_REFUND_APPROVAL_LIMIT)))


@cache
def customers() -> CustomerService:
    return CustomerService(customer_repo)


@cache
def checkout() -> CheckoutService:
    return CheckoutService(catalogue(), stock(), payments(), basket_repo, order_repo, customer_repo, events())


@cache
def orders() -> OrderService:
    return OrderService(order_repo, stock(), refunds(), events())


@cache
def fulfilment() -> FulfilmentService:
    return FulfilmentService(order_repo, stock(), orders())


@cache
def shipping() -> ShippingService:
    return ShippingService(order_repo, couriers(), cheapest, stock(), orders(), events())


@cache
def returns() -> ReturnsService:
    return ReturnsService(return_repo, order_repo, refunds(), stock(), stock(), orders(), events())


@cache
def reports() -> OrderReportService:
    return OrderReportService(order_repo, return_repo)


def wire_stock_events() -> None:
    """OrderService listens to Inventory's stock events (back-orders)."""
    inventory.publisher().subscribe(orders())
