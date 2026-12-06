"""F2 Basket and checkout: online orders and in-store orders.

Placing an order is all or nothing (NFR-SA-01): every line is reserved inside
one transaction, payment is taken after, and every reservation is released if
payment fails.
"""
import logging
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from common.errors import Conflict, DomainError, PaymentFailed, UpstreamError
from contracts import CatalogueQuery, ProductCatalogue, ProductTypeDTO, SkuDTO, StockReservation

from ..dtos import DeliveryOption, Quote, QuoteLine, ShortShipment
from ..enums import DeliveryMethod, LineStatus, OrderChannel, OrderEventType, OrderStatus
from ..events import OrderEventPublisher
from ..gateways import PaymentGateway
from ..models import Basket, Customer, Order, OrderLine, Payment
from ..pricing import gst_on, money
from ..repositories import BasketRepository, CustomerRepository, OrderRepository

log = logging.getLogger("orders.checkout")


class CheckoutService:
    def __init__(self, catalogue: ProductCatalogue, stock: StockReservation, payments: PaymentGateway,
                 baskets: BasketRepository, orders: OrderRepository, customers: CustomerRepository,
                 events: OrderEventPublisher) -> None:
        self._catalogue = catalogue
        self._stock = stock
        self._payments = payments
        self._baskets = baskets
        self._orders = orders
        self._customers = customers
        self._events = events

    # ---- catalogue (FR-OP-01)
    def search(self, query: CatalogueQuery, category: str | None = None) -> list[tuple[SkuDTO, int]]:
        """Sellable SKUs matching the query, each with the quantity available now.

        category is the handling class (STANDARD, FRAGILE, BATTERY), not the product type.
        """
        skus = self._catalogue.search(query)
        if category:
            skus = [s for s in skus if s.category == category.upper()]
        return [(s, self._stock.available(s.code)) for s in skus]

    def product_types(self) -> list[ProductTypeDTO]:
        return self._catalogue.product_types()

    def brands(self) -> list[str]:
        return self._catalogue.brands()

    # ---- basket (FR-OP-02)
    def basket(self, customer: Customer) -> Basket:
        return self._baskets.basket_for(customer)

    def add_to_basket(self, customer: Customer, sku_code: str, qty: int) -> Basket:
        self._require_qty(qty)
        sku = self._catalogue.get_sku(sku_code)  # 404 unless sellable (BR-02)
        basket = self._baskets.basket_for(customer)
        line = self._baskets.line(basket, sku.code)
        if line:
            line.qty += qty
        else:
            line = basket.lines.model(basket=basket, sku_code=sku.code, qty=qty)
        self._baskets.save(line)
        self._baskets.save(basket)
        return basket

    def set_basket_qty(self, customer: Customer, sku_code: str, qty: int) -> Basket:
        self._require_qty(qty)
        basket = self._baskets.basket_for(customer)
        line = self._basket_line(basket, sku_code)
        line.qty = qty
        self._baskets.save(line)
        self._baskets.save(basket)
        return basket

    def remove_from_basket(self, customer: Customer, sku_code: str) -> Basket:
        basket = self._baskets.basket_for(customer)
        self._baskets.delete(self._basket_line(basket, sku_code))
        self._baskets.save(basket)
        return basket

    # ---- quotes (FR-OP-03..05)
    def quote(self, customer: Customer, method: str | None = None) -> Quote:
        basket = self._baskets.basket_for(customer)
        return self.quote_items([(line.sku_code, line.qty) for line in basket.lines.all()], method)

    def quote_items(self, items: list[tuple[str, int]], method: str | None) -> Quote:
        method = self._clean_method(method, required=False)
        lines, unobtainable, weight = [], [], 0
        for code, qty in items:
            try:
                sku = self._catalogue.get_sku(code)
            except DomainError:  # no longer sellable
                unobtainable.append(code)
                continue
            available = self._stock.available(code)
            supply = "FULL" if available >= qty else "PART" if available > 0 else "NONE"
            if supply == "NONE":
                unobtainable.append(code)
            lines.append(QuoteLine(code, sku.name, sku.unit_price, qty, available, supply, sku.unit_price * qty))
            weight += sku.unit_weight_g * qty
        subtotal = sum((line.line_total for line in lines), Decimal("0.00"))
        options = [DeliveryOption(m.value, m.label, self.delivery_charge(weight, m.value)) for m in DeliveryMethod]
        charge = self.delivery_charge(weight, method) if method else None
        charge = charge or Decimal("0.00")
        gst = gst_on(subtotal + charge)
        return Quote(lines, unobtainable, weight, options, method, money(subtotal), charge, gst, money(subtotal + charge + gst))

    def delivery_charge(self, weight_g: int, method: str) -> Decimal | None:
        """FR-OP-04: the charge for the lightest weight band that fits; None if it is too heavy."""
        bands = sorted((r for r in self._orders.rates() if r.method == method), key=lambda r: r.max_weight_g)
        for band in bands:
            if weight_g <= band.max_weight_g:
                return band.charge
        return None

    # ---- placing orders
    def place_order(self, customer: Customer, method: str, address_id: int, token: str,
                    accept_back_order: bool = False) -> Order:
        """UC2: an online order from the customer's basket."""
        method = self._clean_method(method, required=True)
        address = self._customers.get_address(customer, address_id)
        basket = self._baskets.basket_for(customer)
        items = [(line.sku_code, line.qty) for line in basket.lines.all()]
        order = self._place(customer, OrderChannel.ONLINE, items, method, address.as_text(), token, None,
                            accept_back_order, collect_now=False)
        self._baskets.clear(basket)
        return order

    def place_in_store(self, customer: Customer, staff, items: list[tuple[str, int]], collect_now: bool,
                       method: str | None, address_id: int | None, token: str) -> Order:
        """UC3, FR-OP-10: Sales Staff place an order; collect now or home delivery."""
        if collect_now:
            method, ship_to = None, ""
        else:
            method = self._clean_method(method, required=True)
            if address_id is None:
                raise DomainError("'address_id' is required for home delivery.", field="address_id")
            ship_to = self._customers.get_address(customer, address_id).as_text()
        return self._place(customer, OrderChannel.IN_STORE, items, method, ship_to, token, staff,
                           accept_back_order=False, collect_now=collect_now)

    def _place(self, customer: Customer, channel: str, items: list[tuple[str, int]], method: str | None,
               ship_to: str, token: str, staff, accept_back_order: bool, collect_now: bool) -> Order:
        customer.require_active()  # BR-01
        if not items:
            raise DomainError("The basket is empty.")
        for _, qty in items:
            self._require_qty(qty)
        skus = [self._catalogue.get_sku(code) for code, _ in items]  # BR-02: 404 for an unsellable SKU
        weight = sum(s.unit_weight_g * qty for s, (_, qty) in zip(skus, items))
        charge = Decimal("0.00")
        if method:
            charge = self.delivery_charge(weight, method)
            if charge is None:
                raise Conflict(f"The order weighs {weight} g, which is too heavy for {method}.", field="delivery_method")

        # 1. Order and reservations in one transaction (FR-OP-06).
        with transaction.atomic():
            order = Order(customer=customer, channel=channel, delivery_method=method or "", ship_to=ship_to,
                          delivery_charge=charge, placed_by=staff)
            self._orders.save(order)
            short, subtotal = [], Decimal("0.00")
            for n, (sku, (_, qty)) in enumerate(zip(skus, items), start=1):
                line = OrderLine(order=order, line_no=n, sku_code=sku.code, sku_name=sku.name, category=sku.category,
                                 unit_price=sku.unit_price, unit_weight_g=sku.unit_weight_g, qty=qty)
                result = self._stock.reserve(line.ref(), sku.code, qty)
                if not result.ok:
                    if not accept_back_order:
                        short.append(ShortShipment(sku.code, qty, result.shortfall))
                    line.status = LineStatus.BACK_ORDERED
                self._orders.save(line)
                subtotal += line.line_total()
            if short:
                # Rolling back the transaction also undoes the reservations already made.
                transaction.set_rollback(True)
            else:
                order.gst = gst_on(subtotal + charge)
                self._orders.save(order)
                self._orders.record(order, "order", "", OrderStatus.PENDING_PAYMENT, staff)
        if short:
            raise Conflict(
                "Some items cannot be supplied in full. Reduce the quantity, remove the line or accept a back-order.",
                shortfalls=[s.__dict__ for s in short],
            )

        # 2. Payment, outside the transaction (FR-OP-07).
        order = self._orders.get(order.order_no)
        try:
            payment_ref = self._payments.charge(order.total(), token or "", f"order-{order.order_no}")
        except (PaymentFailed, UpstreamError) as exc:
            self._abandon(order, staff, exc.message)
            raise

        # 3. Paid: record it, and hand over at once for collect-now (FR-OP-08, FR-OP-10).
        with transaction.atomic():
            now = timezone.now()
            self._orders.save(Payment(order=order, gateway_ref=payment_ref, amount=order.total(), paid_at=now))
            order.paid_at = now
            before, order.status = order.status, OrderStatus.PAID
            if collect_now:
                for line in order.lines.all():
                    self._stock.commit(line.ref())
                    line.status, line.delivered_at = LineStatus.DELIVERED, now
                    self._orders.save(line)
                    self._orders.record(order, f"line {line.line_no}", LineStatus.RESERVED, LineStatus.DELIVERED, staff,
                                        "collected in store")
                order.status = OrderStatus.DELIVERED
            self._orders.save(order)
            self._orders.record(order, "order", before, order.status, staff, f"paid {payment_ref}")
            self._events.publish(OrderEventType.CONFIRMED, order, f"Order total S${order.total()}.")
        log.info("Order %s placed (%s, %s lines)", order.order_no, channel, len(items))
        return self._orders.get(order.order_no)

    def _abandon(self, order: Order, staff, reason: str) -> None:
        """Payment failed: release every reservation and close the order (NFR-SA-01)."""
        with transaction.atomic():
            for line in order.lines.all():
                if line.status == LineStatus.RESERVED:
                    self._stock.release(line.ref())
                line.status = LineStatus.CANCELLED
                self._orders.save(line)
            order.status = OrderStatus.CANCELLED
            self._orders.save(order)
            self._orders.record(order, "order", OrderStatus.PENDING_PAYMENT, OrderStatus.CANCELLED, staff,
                                f"payment failed: {reason}")
        log.info("Order %s abandoned: payment failed", order.order_no)

    # ---- private
    def _basket_line(self, basket: Basket, sku_code: str):
        line = self._baskets.line(basket, sku_code)
        if line is None:
            raise DomainError(f"'{sku_code}' is not in the basket.", field="sku_code")
        return line

    @staticmethod
    def _require_qty(qty) -> None:
        if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1:
            raise DomainError("qty must be a whole number of at least 1.", field="qty")

    @staticmethod
    def _clean_method(method: str | None, required: bool) -> str | None:
        if not method:
            if required:
                raise DomainError(f"'delivery_method' is required: one of {DeliveryMethod.values}.", field="delivery_method")
            return None
        method = method.upper()
        if method not in DeliveryMethod.values:
            raise DomainError(f"delivery_method must be one of {DeliveryMethod.values}.", field="delivery_method")
        return method
