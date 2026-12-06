"""Django ORM implementations of the Orders repository interfaces."""
from __future__ import annotations

from datetime import datetime

from django.contrib.auth.models import Group, User
from django.db import models
from django.db.models import Count, Q, Sum

from common.errors import NotFound
from common.roles import CUSTOMER

from ..enums import (
    CLOSED_ORDER_STATUSES,
    DeliveryMethod,
    LineStatus,
    NotificationOutcome,
    OrderStatus,
    RefundStatus,
)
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
    StatusChange,
)
from .interfaces import BasketRepository, CustomerRepository, NotificationLog, OrderRepository, ReturnRepository

ORDER_PREFETCH = ("lines", "parcels__items__order_line", "history__actor", "returns")


def _orders():
    return Order.objects.select_related("customer", "payment", "placed_by").prefetch_related(*ORDER_PREFETCH)


class DjangoCustomerRepository(CustomerRepository):
    def get(self, customer_id: str) -> Customer:
        pk = Customer.pk_from(customer_id)
        customer = Customer.objects.filter(pk=pk).prefetch_related("addresses").first() if pk else None
        if customer is None:
            raise NotFound(f"Customer '{customer_id}' not found.")
        return customer

    def for_user(self, user) -> Customer | None:
        return Customer.objects.filter(user=user).prefetch_related("addresses").first() if user.is_authenticated else None

    def find(self, text: str) -> list[Customer]:
        text = (text or "").strip()
        qs = Customer.objects.all()
        if text:
            pk = Customer.pk_from(text)
            qs = qs.filter(Q(pk=pk) if pk else Q(email__iexact=text) | Q(phone=text) | Q(name__icontains=text))
        return list(qs.order_by("name")[:100])

    def email_taken(self, email: str, exclude: Customer | None = None) -> bool:
        customers = Customer.objects.filter(email__iexact=email)
        users = User.objects.filter(username__iexact=email)
        if exclude is not None:
            customers = customers.exclude(pk=exclude.pk)
            if exclude.user_id:
                users = users.exclude(pk=exclude.user_id)
        return customers.exists() or users.exists()

    def create_login(self, email: str, password: str):
        user = User.objects.create_user(username=email.lower(), email=email.lower(), password=password)
        group, _ = Group.objects.get_or_create(name=CUSTOMER)
        user.groups.add(group)
        return user

    def get_address(self, customer: Customer, address_id: int) -> Address:
        address = customer.addresses.filter(pk=address_id).first()
        if address is None:
            raise NotFound(f"Address {address_id} not found.")
        return address

    def preferences(self, customer: Customer) -> NotificationPreference:
        prefs, _ = NotificationPreference.objects.get_or_create(customer=customer)
        return prefs

    def save(self, obj: models.Model) -> None:
        obj.full_clean(validate_unique=False, validate_constraints=False)
        obj.save()

    def delete(self, obj: models.Model) -> None:
        obj.delete()


class DjangoBasketRepository(BasketRepository):
    def basket_for(self, customer: Customer) -> Basket:
        basket, _ = Basket.objects.get_or_create(customer=customer)
        return basket

    def line(self, basket: Basket, sku_code: str) -> BasketLine | None:
        return basket.lines.filter(sku_code=sku_code).first()

    def save(self, obj: models.Model) -> None:
        obj.save()

    def delete(self, obj: models.Model) -> None:
        obj.delete()

    def clear(self, basket: Basket) -> None:
        basket.lines.all().delete()


class DjangoOrderRepository(OrderRepository):
    def get(self, order_no: str, for_update: bool = False) -> Order:
        pk = Order.pk_from(order_no)
        qs = _orders()
        if for_update:
            qs = qs.select_for_update(of=("self",))
        order = qs.filter(pk=pk).first() if pk else None
        if order is None:
            raise NotFound(f"Order '{order_no}' not found.")
        return order

    def list(self, customer: Customer | None = None, status: str | None = None, limit: int = 200) -> list[Order]:
        qs = _orders().exclude(status=OrderStatus.PENDING_PAYMENT)
        if customer is not None:
            qs = qs.filter(customer=customer)
        if status:
            qs = qs.filter(status=status)
        return list(qs[:limit])

    def pick_queue(self) -> list[Order]:
        waiting = OrderLine.objects.filter(status=LineStatus.RESERVED, pick_lines__isnull=True)
        qs = (
            _orders()
            .filter(pk__in=waiting.values("order_id"))
            .exclude(status__in=(*CLOSED_ORDER_STATUSES, OrderStatus.PENDING_PAYMENT))
        )
        # FR-FL-01: Next day first, then oldest first.
        return sorted(qs, key=lambda o: (o.delivery_method != DeliveryMethod.NEXT_DAY, o.paid_at or o.placed_at, o.pk))

    def back_ordered(self, sku_code: str) -> list[OrderLine]:
        return list(
            OrderLine.objects.select_for_update()
            .select_related("order__customer")
            .filter(sku_code=sku_code, status=LineStatus.BACK_ORDERED)
            .order_by("order__paid_at", "order_id", "line_no")
        )

    def open_orders(self) -> list[Order]:
        return list(_orders().exclude(status__in=(*CLOSED_ORDER_STATUSES, OrderStatus.PENDING_PAYMENT)))

    def paid_between(self, start: datetime, end: datetime) -> list[Order]:
        return list(_orders().filter(paid_at__gte=start, paid_at__lt=end))

    def count_by_status(self) -> dict[str, int]:
        rows = Order.objects.values("status").annotate(n=Count("id"))
        return {row["status"]: row["n"] for row in rows}

    def get_pick_list(self, pick_list_id: int) -> PickList:
        pick_list = (
            PickList.objects.select_related("created_by")
            .prefetch_related("lines__order_line__order")
            .filter(pk=pick_list_id)
            .first()
        )
        if pick_list is None:
            raise NotFound(f"Pick list {pick_list_id} not found.")
        return pick_list

    def get_pick_line(self, pick_line_id: int, for_update: bool = False) -> PickLine:
        qs = PickLine.objects.select_related("order_line__order__customer", "pick_list")
        if for_update:
            qs = qs.select_for_update(of=("self",))
        line = qs.filter(pk=pick_line_id).first()
        if line is None:
            raise NotFound(f"Pick line {pick_line_id} not found.")
        return line

    def pending_put_backs(self) -> list[PickLine]:
        return list(PickLine.objects.select_related("order_line__order").filter(put_back="PENDING"))

    def get_parcel(self, parcel_id: int, for_update: bool = False) -> Parcel:
        qs = Parcel.objects.select_related("order__customer").prefetch_related("items__order_line")
        if for_update:
            qs = qs.select_for_update(of=("self",))
        parcel = qs.filter(pk=parcel_id).first()
        if parcel is None:
            raise NotFound(f"Parcel {parcel_id} not found.")
        return parcel

    def parcel_by_tracking(self, tracking_no: str) -> Parcel:
        parcel = Parcel.objects.filter(tracking_no=tracking_no).first() if tracking_no else None
        if parcel is None:
            raise NotFound(f"No parcel with tracking number '{tracking_no}'.")
        return self.get_parcel(parcel.pk, for_update=True)

    def parcels_despatched_between(self, start: datetime, end: datetime) -> list[Parcel]:
        return list(
            Parcel.objects.select_related("order")
            .filter(despatched_at__gte=start, despatched_at__lt=end)
            .order_by("courier_code", "id")
        )

    def count_parcels(self, status: str) -> int:
        return Parcel.objects.filter(status=status).count()

    def rates(self) -> list[DeliveryRate]:
        return list(DeliveryRate.objects.all())

    def get_refund(self, refund_id: int, for_update: bool = False) -> Refund:
        qs = Refund.objects.select_related("payment__order__customer", "order_line", "return_line")
        if for_update:
            qs = qs.select_for_update(of=("self",))
        refund = qs.filter(pk=refund_id).first()
        if refund is None:
            raise NotFound(f"Refund {refund_id} not found.")
        return refund

    def record(self, order, subject, from_status, to_status, actor=None, note="", return_line=None) -> None:
        if from_status == to_status:
            return
        StatusChange.objects.create(
            order=order,
            return_line=return_line,
            subject=subject,
            from_status=from_status or "",
            to_status=to_status,
            actor=actor if getattr(actor, "is_authenticated", False) else None,
            note=note[:255],
        )

    def save(self, obj: models.Model) -> None:
        obj.full_clean(validate_unique=False, validate_constraints=False)
        obj.save()

    def delete(self, obj: models.Model) -> None:
        obj.delete()


class DjangoReturnRepository(ReturnRepository):
    def get(self, return_no: str) -> ReturnRequest:
        pk = ReturnRequest.pk_from(return_no)
        request = (
            ReturnRequest.objects.select_related("order__customer")
            .prefetch_related("lines__order_line", "lines__refund", "lines__history__actor")
            .filter(pk=pk)
            .first()
            if pk
            else None
        )
        if request is None:
            raise NotFound(f"Return '{return_no}' not found.")
        return request

    def list(self, customer: Customer | None = None, stage: str | None = None) -> list[ReturnRequest]:
        qs = ReturnRequest.objects.select_related("order__customer").prefetch_related(
            "lines__order_line", "lines__refund"
        )
        if customer is not None:
            qs = qs.filter(order__customer=customer)
        if stage:
            qs = qs.filter(lines__stage=stage).distinct()
        return list(qs[:200])

    def get_line(self, line_id: int, for_update: bool = False) -> ReturnLine:
        qs = ReturnLine.objects.select_related("request__order__customer", "request__order__payment", "order_line__order")
        if for_update:
            qs = qs.select_for_update(of=("self",))
        line = qs.filter(pk=line_id).first()
        if line is None:
            raise NotFound(f"Return line {line_id} not found.")
        return line

    def returned_qty(self, order_line: OrderLine) -> int:
        return order_line.return_lines.aggregate(n=Sum("qty"))["n"] or 0

    def received_serials(self, order_line: OrderLine) -> set[str]:
        return set(order_line.return_lines.exclude(serial_no="").values_list("serial_no", flat=True))

    def lines(self, stage: str | None = None, outcome: str | None = None) -> list[ReturnLine]:
        qs = ReturnLine.objects.select_related("request__order", "order_line", "refund")
        if stage:
            qs = qs.filter(stage=stage)
        if outcome:
            qs = qs.filter(outcome=outcome)
        return list(qs)

    def issued_refunds(self) -> list[Refund]:
        return list(Refund.objects.select_related("return_line").filter(status=RefundStatus.ISSUED))

    def save(self, obj: models.Model) -> None:
        obj.full_clean(validate_unique=False, validate_constraints=False)
        obj.save()


class DjangoNotificationLog(NotificationLog):
    def append(self, record: NotificationRecord) -> None:
        record.save()

    def queued(self) -> list[NotificationRecord]:
        return list(
            NotificationRecord.objects.select_related("customer")
            .filter(outcome=NotificationOutcome.QUEUED)
            .order_by("customer_id", "channel", "created_at")
        )

    def recent(self, customer: Customer | None = None, limit: int = 100) -> list[NotificationRecord]:
        qs = NotificationRecord.objects.select_related("customer")
        if customer is not None:
            qs = qs.filter(customer=customer)
        return list(qs[:limit])
