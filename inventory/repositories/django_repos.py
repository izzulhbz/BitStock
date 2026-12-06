"""Django ORM implementations of the repository interfaces."""
from __future__ import annotations

from datetime import date, datetime, time

from django.db import models
from django.db.models import Max, Q
from django.utils import timezone

from contracts import CatalogueQuery

from ..enums import OPEN_PO_STATUSES, CountStatus, MovementType, POStatus, ReservationStatus, StockStatus
from ..errors import NotFound
from ..models import (
    BatchStock,
    Brand,
    CycleCount,
    Product,
    ProductType,
    PurchaseOrder,
    PurchaseOrderLine,
    Reservation,
    SerialisedStock,
    Sku,
    StockMovement,
    StockUnit,
    Supplier,
    SupplierSku,
    spec_match_text,
)
from .interfaces import (
    MovementLog,
    ProductRepository,
    PurchaseOrderRepository,
    StockRepository,
    SupplierRepository,
)

ON_HAND_STATUSES = (StockStatus.AVAILABLE, StockStatus.RESERVED, StockStatus.QUARANTINED)


def _get_sku(code: str, for_update: bool = False) -> Sku:
    qs = Sku.objects.select_related("product")
    if for_update:
        qs = qs.select_for_update()
    try:
        return qs.get(code=code)
    except Sku.DoesNotExist:
        raise NotFound(f"SKU '{code}' not found.") from None


def _leaf_units(batch_qs, serial_qs) -> list[StockUnit]:
    units = list(batch_qs) + list(serial_qs)
    units.sort(key=lambda u: (u.received_on, u.pk))
    return units


class DjangoProductRepository(ProductRepository):
    def get_product(self, product_id: int) -> Product:
        try:
            return Product.objects.get(pk=product_id)
        except Product.DoesNotExist:
            raise NotFound(f"Product {product_id} not found.") from None

    def get_sku(self, code: str) -> Sku:
        return _get_sku(code)

    def sku_exists(self, code: str) -> bool:
        return Sku.objects.filter(code=code).exists()

    def search(self, query: CatalogueQuery, category: str | None = None, active: bool | None = None) -> list[Sku]:
        qs = Sku.objects.select_related("product", "product__product_type", "product__brand")
        for word in (query.text or "").split():
            qs = qs.filter(
                Q(code__icontains=word) | Q(product__name__icontains=word) | Q(product__brand__name__icontains=word)
                | Q(product__product_type__name__icontains=word)
            )
        if query.type_slug:
            qs = qs.filter(product__product_type__in=self.get_type(query.type_slug).subtree())
        if query.brand:
            qs = qs.filter(product__brand__name__iexact=query.brand)
        if category:
            qs = qs.filter(product__category=category)
        if active is True:
            qs = qs.filter(is_active=True, product__is_active=True)
        elif active is False:
            qs = qs.filter(Q(is_active=False) | Q(product__is_active=False))
        skus = list(qs.order_by("code"))
        if query.specs:
            # Spec values live in JSON and can be numbers, text or yes/no, so they are compared here, normalised.
            wanted = {key: {spec_match_text(v) for v in values} for key, values in query.specs.items() if values}

            def matches(sku: Sku) -> bool:
                specs = sku.specs()
                return all(key in specs and spec_match_text(specs[key]) in values for key, values in wanted.items())

            skus = [sku for sku in skus if matches(sku)]
        return skus

    def get_type(self, slug: str) -> ProductType:
        try:
            return ProductType.objects.select_related("parent").get(slug=slug)
        except ProductType.DoesNotExist:
            raise NotFound(f"Product type '{slug}' not found.", field="type_slug") from None

    def types(self) -> list[ProductType]:
        nodes = list(ProductType.objects.select_related("parent").prefetch_related("spec_fields"))
        children: dict[int | None, list[ProductType]] = {}
        for node in nodes:
            children.setdefault(node.parent_id, []).append(node)
        ordered, todo = [], list(children.get(None, []))
        while todo:  # depth first, so every parent comes before its children
            node = todo.pop(0)
            ordered.append(node)
            todo[:0] = children.get(node.pk, [])
        return ordered

    def get_brand(self, name: str) -> Brand:
        try:
            return Brand.objects.get(name__iexact=(name or "").strip())
        except Brand.DoesNotExist:
            raise NotFound(f"Brand '{name}' not found.", field="brand") from None

    def brands(self) -> list[Brand]:
        return list(Brand.objects.order_by("name"))

    def sellable_skus(self) -> list[Sku]:
        return list(Sku.objects.select_related("product").filter(is_active=True, product__is_active=True))

    def save(self, obj: models.Model) -> None:
        obj.full_clean()
        obj.save()


class DjangoStockRepository(StockRepository):
    def sku(self, code: str, for_update: bool = False) -> Sku:
        return _get_sku(code, for_update)

    def units_for_update(self, sku_code: str) -> list[StockUnit]:
        sku = _get_sku(sku_code, for_update=True)  # the SKU row is the lock for its stock
        return _leaf_units(
            BatchStock.objects.select_for_update().filter(sku=sku, status=StockStatus.AVAILABLE),
            SerialisedStock.objects.select_for_update().filter(sku=sku, status=StockStatus.AVAILABLE),
        )

    def units_for(self, sku_code: str) -> list[StockUnit]:
        sku = _get_sku(sku_code)
        return _leaf_units(
            BatchStock.objects.filter(sku=sku, status__in=ON_HAND_STATUSES),
            SerialisedStock.objects.filter(sku=sku, status__in=ON_HAND_STATUSES),
        )

    def units_at(self, location_code: str, sku_code: str | None = None, for_update: bool = False) -> list[StockUnit]:
        batch = BatchStock.objects.select_related("sku").filter(location_code=location_code, status__in=ON_HAND_STATUSES)
        serial = SerialisedStock.objects.select_related("sku").filter(
            location_code=location_code, status__in=ON_HAND_STATUSES
        )
        if sku_code:
            batch, serial = batch.filter(sku__code=sku_code), serial.filter(sku__code=sku_code)
        if for_update:
            batch, serial = batch.select_for_update(), serial.select_for_update()
        return _leaf_units(batch, serial)

    def units_on_hand(self) -> list[StockUnit]:
        return _leaf_units(
            BatchStock.objects.select_related("sku").filter(status__in=ON_HAND_STATUSES),
            SerialisedStock.objects.select_related("sku").filter(status__in=ON_HAND_STATUSES),
        )

    def get_unit(self, unit_ref: str, for_update: bool = False) -> StockUnit:
        try:
            unit_id = int(unit_ref)
            base = StockUnit.objects.select_related("sku").get(pk=unit_id)
        except (TypeError, ValueError, StockUnit.DoesNotExist):
            raise NotFound(f"Stock unit '{unit_ref}' not found.") from None
        if for_update:
            _get_sku(base.sku.code, for_update=True)
            model = BatchStock if hasattr(base, "batchstock") else SerialisedStock
            return model.objects.select_for_update().select_related("sku").get(pk=unit_id)
        return base.leaf()

    def existing_serials(self, serials: list[str]) -> list[str]:
        return list(SerialisedStock.objects.filter(serial_no__in=serials).values_list("serial_no", flat=True))

    def find_reservation(self, order_line_ref: str) -> Reservation | None:
        return Reservation.objects.filter(order_line_ref=order_line_ref).first()

    def get_reservation(self, order_line_ref: str, for_update: bool = False) -> Reservation:
        qs = Reservation.objects.select_related("sku")
        if for_update:
            qs = qs.select_for_update()
        try:
            return qs.get(order_line_ref=order_line_ref)
        except Reservation.DoesNotExist:
            raise NotFound(f"Reservation '{order_line_ref}' not found.") from None

    def has_open_reservations(self, sku_codes: list[str]) -> bool:
        return Reservation.objects.filter(sku__code__in=sku_codes, status=ReservationStatus.RESERVED).exists()

    def get_count(self, count_id: int, for_update: bool = False) -> CycleCount:
        qs = CycleCount.objects.all()
        if for_update:
            qs = qs.select_for_update()
        try:
            return qs.get(pk=count_id)
        except CycleCount.DoesNotExist:
            raise NotFound(f"Cycle count {count_id} not found.") from None

    def open_count_at(self, location_code: str) -> CycleCount | None:
        return CycleCount.objects.filter(
            location_code=location_code, status__in=(CountStatus.OPEN, CountStatus.SUBMITTED)
        ).first()

    def save(self, obj: models.Model) -> None:
        obj.full_clean(validate_unique=False, validate_constraints=False)
        obj.save()


class DjangoSupplierRepository(SupplierRepository):
    def get(self, supplier_id: int) -> Supplier:
        try:
            return Supplier.objects.get(pk=supplier_id)
        except Supplier.DoesNotExist:
            raise NotFound(f"Supplier {supplier_id} not found.") from None

    def list(self, active: bool | None = None) -> list[Supplier]:
        qs = Supplier.objects.all()
        if active is not None:
            qs = qs.filter(is_active=active)
        return list(qs)

    def get_sku(self, code: str) -> Sku:
        return _get_sku(code)

    def options_for(self, sku_code: str) -> list[SupplierSku]:
        return list(
            SupplierSku.objects.select_related("supplier", "sku").filter(sku__code=sku_code, supplier__is_active=True)
        )

    def get_link(self, supplier_id: int, sku_code: str) -> SupplierSku | None:
        return SupplierSku.objects.select_related("supplier", "sku").filter(
            supplier_id=supplier_id, sku__code=sku_code
        ).first()

    def clear_preferred(self, sku_code: str) -> None:
        SupplierSku.objects.filter(sku__code=sku_code, is_preferred=True).update(is_preferred=False)

    def name_taken(self, name: str, exclude_id: int | None = None) -> bool:
        return Supplier.objects.filter(name__iexact=name.strip()).exclude(pk=exclude_id).exists()

    def order_count(self, supplier_id: int) -> int:
        return PurchaseOrder.objects.filter(supplier_id=supplier_id).count()

    def save(self, obj: models.Model) -> None:
        obj.full_clean(validate_unique=False, validate_constraints=False)
        obj.save()

    def delete(self, obj: models.Model) -> None:
        obj.delete()


class DjangoPurchaseOrderRepository(PurchaseOrderRepository):
    def get(self, po_id: int, for_update: bool = False) -> PurchaseOrder:
        qs = PurchaseOrder.objects.select_related("supplier")
        if for_update:
            qs = qs.select_for_update()
        try:
            return qs.get(pk=po_id)
        except PurchaseOrder.DoesNotExist:
            raise NotFound(f"Purchase order {po_id} not found.") from None

    def list(self, status: str | None = None) -> list[PurchaseOrder]:
        qs = PurchaseOrder.objects.select_related("supplier").prefetch_related("lines__sku")
        if status:
            qs = qs.filter(status=status)
        return list(qs)

    def get_line(self, line_id: int, for_update: bool = False) -> PurchaseOrderLine:
        qs = PurchaseOrderLine.objects.select_related("po", "sku")
        if for_update:
            qs = qs.select_for_update()
        try:
            return qs.get(pk=line_id)
        except PurchaseOrderLine.DoesNotExist:
            raise NotFound(f"Purchase order line {line_id} not found.") from None

    def open_lines(self, sku_code: str) -> list[PurchaseOrderLine]:
        lines = PurchaseOrderLine.objects.select_related("po").filter(sku__code=sku_code, po__status__in=OPEN_PO_STATUSES)
        return [line for line in lines if line.outstanding() > 0]

    def open_orders(self) -> list[PurchaseOrder]:
        return list(
            PurchaseOrder.objects.select_related("supplier")
            .prefetch_related("lines__sku")
            .filter(status__in=OPEN_PO_STATUSES)
        )

    def received_since(self, since: date) -> list[PurchaseOrder]:
        start = timezone.make_aware(datetime.combine(since, time.min))
        return list(
            PurchaseOrder.objects.select_related("supplier").filter(
                status=POStatus.RECEIVED, received_at__isnull=False, sent_at__isnull=False, received_at__gte=start
            )
        )

    def save(self, obj: models.Model) -> None:
        obj.full_clean(validate_unique=False, validate_constraints=False)
        obj.save()


class DjangoMovementLog(MovementLog):
    def append(self, movement: StockMovement) -> None:
        movement.save()

    def history(self, sku_code: str, limit: int = 200) -> list[StockMovement]:
        return list(
            StockMovement.objects.select_related("user", "sku").filter(sku__code=sku_code).order_by("-at", "-id")[:limit]
        )

    def last_out_dates(self) -> dict[int, datetime]:
        rows = StockMovement.objects.filter(type=MovementType.SHIP).values("sku_id").annotate(last=Max("at"))
        return {row["sku_id"]: row["last"] for row in rows}
