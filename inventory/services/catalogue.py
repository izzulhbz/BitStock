"""F1 Product catalogue. Also serves the Orders module through ProductCatalogue."""
from decimal import Decimal, InvalidOperation

from django.db import transaction

from contracts import ProductCatalogue, SkuDTO

from ..enums import ProductCategory, TrackingMethod
from ..errors import Conflict, DomainError, NotFound
from ..models import Product, Sku
from ..repositories import ProductRepository, StockRepository

PRODUCT_FIELDS = {"name", "description", "category"}
SKU_FIELDS = {"variant", "unit_weight_g", "unit_price", "reorder_point", "reorder_qty"}


def _to_dto(sku: Sku) -> SkuDTO:
    return SkuDTO(
        code=sku.code,
        name=sku.product.name,
        unit_price=sku.unit_price,
        unit_weight_g=sku.unit_weight_g,
        category=sku.product.category,
    )


def _decimal(value, name: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise DomainError(f"{name} must be a number.", field=name) from None
    if result < 0:
        raise DomainError(f"{name} cannot be negative.", field=name)
    return result


class CatalogueService(ProductCatalogue):
    def __init__(self, products: ProductRepository, stock: StockRepository) -> None:
        self._products = products
        self._stock = stock

    # ---- Inventory Manager operations
    def create_product(self, name: str, category: str, description: str = "") -> Product:
        if category not in ProductCategory.values:
            raise DomainError(f"category must be one of {ProductCategory.values}.", field="category")
        product = Product(name=name.strip(), category=category, description=description or "")
        self._products.save(product)
        return product

    def add_sku(
        self,
        product_id: int,
        code: str,
        variant: dict,
        unit_weight_g: int,
        unit_price,
        tracking: str,
        reorder_point: int = 0,
        reorder_qty: int = 0,
    ) -> Sku:
        product = self._products.get_product(product_id)
        code = code.strip().upper()
        if self._products.sku_exists(code):
            raise Conflict(f"SKU code '{code}' already exists.", field="code")
        if tracking not in TrackingMethod.values:
            raise DomainError(f"tracking must be one of {TrackingMethod.values}.", field="tracking")
        sku = Sku(
            product=product,
            code=code,
            variant=variant or {},
            unit_weight_g=unit_weight_g,
            unit_price=_decimal(unit_price, "unit_price"),
            tracking=tracking,
            reorder_point=reorder_point,
            reorder_qty=reorder_qty,
        )
        self._products.save(sku)
        return sku

    def update_product(self, product_id: int, changes: dict) -> Product:
        product = self._products.get_product(product_id)
        unknown = set(changes) - PRODUCT_FIELDS
        if unknown:
            raise DomainError(f"Cannot change {sorted(unknown)} on a product.", allowed=sorted(PRODUCT_FIELDS))
        if "category" in changes and changes["category"] not in ProductCategory.values:
            raise DomainError(f"category must be one of {ProductCategory.values}.", field="category")
        for name, value in changes.items():
            setattr(product, name, value)
        self._products.save(product)
        return product

    def update_sku(self, code: str, changes: dict) -> Sku:
        sku = self._products.get_sku(code)
        unknown = set(changes) - SKU_FIELDS
        if unknown:
            raise DomainError(
                f"Cannot change {sorted(unknown)} on a SKU (code and tracking are fixed).", allowed=sorted(SKU_FIELDS)
            )
        if "unit_price" in changes:
            changes["unit_price"] = _decimal(changes["unit_price"], "unit_price")
        for name, value in changes.items():
            setattr(sku, name, value)
        self._products.save(sku)
        return sku

    def deactivate_sku(self, code: str) -> None:
        with transaction.atomic():
            sku = self._stock.sku(code, for_update=True)
            if self._stock.has_open_reservations([sku.code]):
                # FR-PC-04
                raise Conflict(f"SKU {sku.code} has reserved stock and cannot be deactivated.")
            sku.deactivate()
            self._products.save(sku)

    def deactivate_product(self, product_id: int) -> None:
        with transaction.atomic():
            product = self._products.get_product(product_id)
            codes = list(product.skus.values_list("code", flat=True))
            if codes and self._stock.has_open_reservations(codes):
                raise Conflict(f"Product {product.name} has SKUs with reserved stock and cannot be deactivated.")
            product.deactivate()
            self._products.save(product)

    # ---- Read operations
    def browse(self, text: str = "", category: str | None = None, active: bool | None = None) -> list[Sku]:
        return self._products.search(text, category, active)

    def sku(self, code: str) -> Sku:
        return self._products.get_sku(code)

    def product(self, product_id: int) -> Product:
        return self._products.get_product(product_id)

    # ---- ProductCatalogue contract (Orders module sees sellable SKUs only)
    def get_sku(self, code: str) -> SkuDTO:
        sku = self._products.get_sku(code)
        if not sku.is_sellable:
            raise NotFound(f"SKU '{code}' is not available for sale.")
        return _to_dto(sku)

    def search(self, text: str) -> list[SkuDTO]:
        return [_to_dto(sku) for sku in self._products.search(text, active=True)]
