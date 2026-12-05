"""F5 Supplier management."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from django.db import transaction

from ..enums import TrustGroup
from ..errors import Conflict, DomainError, NotFound
from ..models import Supplier, SupplierSku
from ..repositories import SupplierRepository

SUPPLIER_FIELDS = {"name", "contact_email", "lead_time_days", "trust_group"}


class SupplierService:
    def __init__(self, suppliers: SupplierRepository) -> None:
        self._suppliers = suppliers

    def list(self, active: bool | None = None) -> list[Supplier]:
        return self._suppliers.list(active)

    def get(self, supplier_id: int) -> Supplier:
        return self._suppliers.get(supplier_id)

    def create(self, name: str, contact_email: str, lead_time_days: int, trust_group: str) -> Supplier:
        self._check_trust_group(trust_group)
        if self._suppliers.name_taken(name):
            raise Conflict(f"A supplier named '{name}' already exists.", field="name")
        supplier = Supplier(
            name=name.strip(), contact_email=contact_email, lead_time_days=lead_time_days, trust_group=trust_group
        )
        self._suppliers.save(supplier)
        return supplier

    def update(self, supplier_id: int, changes: dict) -> Supplier:
        supplier = self._suppliers.get(supplier_id)
        unknown = set(changes) - SUPPLIER_FIELDS
        if unknown:
            raise DomainError(f"Cannot change {sorted(unknown)} on a supplier.", allowed=sorted(SUPPLIER_FIELDS))
        if "trust_group" in changes:
            self._check_trust_group(changes["trust_group"])
        for name, value in changes.items():
            setattr(supplier, name, value)
        self._suppliers.save(supplier)
        return supplier

    def deactivate(self, supplier_id: int) -> None:
        supplier = self._suppliers.get(supplier_id)
        supplier.deactivate()
        self._suppliers.save(supplier)

    def link_sku(self, supplier_id: int, sku_code: str, unit_cost) -> SupplierSku:
        supplier = self._suppliers.get(supplier_id)
        sku = self._suppliers.get_sku(sku_code)
        try:
            cost = Decimal(str(unit_cost))
        except (InvalidOperation, TypeError):
            raise DomainError("unit_cost must be a number.", field="unit_cost") from None
        link = self._suppliers.get_link(supplier.pk, sku.code) or SupplierSku(supplier=supplier, sku=sku)
        link.unit_cost = cost
        self._suppliers.save(link)
        return link

    def set_preferred(self, supplier_id: int, sku_code: str) -> SupplierSku:
        with transaction.atomic():
            link = self._suppliers.get_link(supplier_id, sku_code)
            if link is None:
                raise NotFound(f"Supplier {supplier_id} does not supply {sku_code}. Link the SKU first.")
            # FR-SM-04: at most one preferred supplier per SKU.
            self._suppliers.clear_preferred(sku_code)
            link.is_preferred = True
            self._suppliers.save(link)
        return link

    @staticmethod
    def _check_trust_group(value: str) -> None:
        if value not in TrustGroup.values:
            raise DomainError(f"trust_group must be one of {TrustGroup.values}.", field="trust_group")
