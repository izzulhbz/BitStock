"""Handling rules: one per product category (Strategy pattern).

These are plain classes, not database tables: a product's category selects its rule.
"""
from abc import ABC, abstractmethod

from .enums import ProductCategory, ShippingMode


class HandlingRule(ABC):
    @abstractmethod
    def pack_instructions(self) -> str: ...

    @abstractmethod
    def can_ship_by(self, mode: ShippingMode) -> bool: ...

    def allowed_modes(self) -> list[str]:
        return [m.value for m in ShippingMode if self.can_ship_by(m)]


class StandardRule(HandlingRule):
    def pack_instructions(self) -> str:
        return "Standard carton with void fill."

    def can_ship_by(self, mode: ShippingMode) -> bool:
        return True


class FragileRule(HandlingRule):
    def pack_instructions(self) -> str:
        return "Double-box with bubble wrap; label FRAGILE on all sides."

    def can_ship_by(self, mode: ShippingMode) -> bool:
        # Long sea transit with repeated handling is not allowed for fragile goods.
        return mode != ShippingMode.SEA


class BatteryRule(HandlingRule):
    def pack_instructions(self) -> str:
        return "Anti-static bag, terminals taped, UN3481 lithium battery label."

    def can_ship_by(self, mode: ShippingMode) -> bool:
        # Loose lithium batteries are restricted on air freight.
        return mode != ShippingMode.AIR


_RULES: dict[str, HandlingRule] = {
    ProductCategory.STANDARD: StandardRule(),
    ProductCategory.FRAGILE: FragileRule(),
    ProductCategory.BATTERY: BatteryRule(),
}


def rule_for(category: str) -> HandlingRule:
    return _RULES[ProductCategory(category)]
