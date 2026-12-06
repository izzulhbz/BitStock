"""F1 Product catalogue. Also serves the Orders module through ProductCatalogue."""
from decimal import Decimal, InvalidOperation

from django.db import transaction

from contracts import CatalogueQuery, ProductCatalogue, ProductTypeDTO, SkuDTO, SpecFieldDTO

from ..enums import ProductCategory, SpecKind, TrackingMethod
from ..errors import Conflict, DomainError, NotFound
from ..models import Brand, Product, ProductType, Sku, SpecField, spec_json
from ..repositories import ProductRepository, StockRepository

PRODUCT_FIELDS = {"name", "description", "category", "type_slug", "brand", "specs", "warranty_months"}
SKU_FIELDS = {"variant", "unit_weight_g", "unit_price", "reorder_point", "reorder_qty"}


def _to_dto(sku: Sku) -> SkuDTO:
    product = sku.product
    return SkuDTO(
        code=sku.code,
        name=product.name,
        unit_price=sku.unit_price,
        unit_weight_g=sku.unit_weight_g,
        category=product.category,
        brand=product.brand.name if product.brand_id else None,
        type_slug=product.product_type.slug,
        specs=sku.specs(),
        warranty_months=product.warranty_months,
        variant=dict(sku.variant or {}),
    )


def _type_dto(ptype: ProductType) -> ProductTypeDTO:
    return ProductTypeDTO(
        slug=ptype.slug,
        name=ptype.name,
        parent_slug=ptype.parent.slug if ptype.parent_id else None,
        spec_fields=[SpecFieldDTO(f.key, f.label, f.kind, f.unit, f.filterable) for f in ptype.all_spec_fields()],
    )


def _decimal(value, name: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError):
        raise DomainError(f"{name} must be a number.", field=name) from None
    if result < 0:
        raise DomainError(f"{name} cannot be negative.", field=name)
    return result


def _months(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise DomainError("warranty_months must be a whole number of months, 0 or more.", field="warranty_months")
    return value


class CatalogueService(ProductCatalogue):
    def __init__(self, products: ProductRepository, stock: StockRepository) -> None:
        self._products = products
        self._stock = stock

    # ---- Inventory Manager operations
    def create_type(self, slug: str, name: str, parent_slug: str | None = None, spec_fields: list[dict] | None = None,
                    sort_order: int = 0) -> ProductType:
        """A product type, under a parent type or at the top, with the spec fields its products record."""
        slug = (slug or "").strip().lower()
        if not (name or "").strip():
            raise DomainError("'name' is required.", field="name")
        if any(t.slug == slug for t in self._products.types()):
            raise Conflict(f"Product type '{slug}' already exists.", field="slug")
        parent = self._type(parent_slug, field="parent_slug") if parent_slug else None
        if spec_fields is not None and not isinstance(spec_fields, list):
            raise DomainError("'spec_fields' must be a list.", field="spec_fields")
        with transaction.atomic():
            ptype = ProductType(slug=slug, name=name.strip(), parent=parent, sort_order=sort_order)
            self._products.save(ptype)
            seen = set()
            for i, item in enumerate(spec_fields or []):
                if not isinstance(item, dict):
                    raise DomainError("Each spec field must be an object with key, label and kind.", field="spec_fields")
                key = str(item.get("key") or "").strip()
                if key in seen:
                    raise DomainError(f"Spec field '{key}' is listed twice.", field="spec_fields")
                seen.add(key)
                kind = str(item.get("kind") or SpecKind.TEXT).upper()
                if kind not in SpecKind.values:
                    raise DomainError(f"Spec field kind must be one of {SpecKind.values}.", field="spec_fields")
                self._products.save(SpecField(
                    product_type=ptype, key=key, label=str(item.get("label") or key).strip(), kind=kind,
                    unit=str(item.get("unit") or "").strip(), filterable=bool(item.get("filterable", False)), sort_order=i,
                ))
        return ptype

    def create_brand(self, name: str) -> Brand:
        name = (name or "").strip()
        if not name:
            raise DomainError("'name' is required.", field="name")
        if any(b.name.lower() == name.lower() for b in self._products.brands()):
            raise Conflict(f"Brand '{name}' already exists.", field="name")
        brand = Brand(name=name)
        self._products.save(brand)
        return brand

    def create_product(self, name: str, type_slug: str, brand: str | None, category: str, specs: dict | None = None,
                       warranty_months: int = 0, description: str = "") -> Product:
        if category not in ProductCategory.values:
            raise DomainError(f"category must be one of {ProductCategory.values}.", field="category")
        ptype = self._type(type_slug)
        product = Product(
            name=(name or "").strip(),
            description=description or "",
            product_type=ptype,
            brand=self._brand(brand) if brand else None,
            category=category,
            specs=self.check_specs(ptype, specs),
            warranty_months=_months(warranty_months),
        )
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
            variant=self.check_variant(product, variant),
            unit_weight_g=unit_weight_g,
            unit_price=_decimal(unit_price, "unit_price"),
            tracking=tracking,
            reorder_point=reorder_point,
            reorder_qty=reorder_qty,
        )
        self._products.save(sku)
        return sku

    def update_product(self, product_id: int, changes: dict) -> Product:
        """Change a product. 'specs' replaces the whole set, and is checked again when the type changes."""
        product = self._products.get_product(product_id)
        unknown = set(changes) - PRODUCT_FIELDS
        if unknown:
            raise DomainError(f"Cannot change {sorted(unknown)} on a product.", allowed=sorted(PRODUCT_FIELDS))
        changes = dict(changes)
        if "category" in changes and changes["category"] not in ProductCategory.values:
            raise DomainError(f"category must be one of {ProductCategory.values}.", field="category")
        skus_to_save = []
        if "type_slug" in changes:
            product.product_type = self._type(changes.pop("type_slug"))
            changes.setdefault("specs", product.specs)
            for sku in product.skus.all():
                try:
                    sku.variant = self.check_specs(product.product_type, sku.variant, field="variant")
                except DomainError as e:
                    raise DomainError(f"SKU {sku.code}: {e.message} Change its variant first.", **e.details) from None
                skus_to_save.append(sku)
        if "brand" in changes:
            brand = changes.pop("brand")
            product.brand = self._brand(brand) if brand else None
        if "specs" in changes:
            product.specs = self.check_specs(product.product_type, changes.pop("specs"))
        if "warranty_months" in changes:
            product.warranty_months = _months(changes.pop("warranty_months"))
        for name, value in changes.items():
            setattr(product, name, value)
        with transaction.atomic():
            self._products.save(product)
            for sku in skus_to_save:
                self._products.save(sku)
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
        if "variant" in changes:
            changes["variant"] = self.check_variant(sku.product, changes["variant"], exclude_code=sku.code)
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
    def browse(self, query: CatalogueQuery, category: str | None = None, active: bool | None = None) -> list[Sku]:
        return self._products.search(query, category, active)

    def sku(self, code: str) -> Sku:
        return self._products.get_sku(code)

    def product(self, product_id: int) -> Product:
        return self._products.get_product(product_id)

    def check_specs(self, product_type: ProductType, specs, field: str = "specs") -> dict:
        """Check spec values against the type's fields (its own and inherited) and return them ready to store.

        field names what is being checked in errors: 'specs' on a product, 'variant' on a SKU.
        """
        if specs in (None, ""):
            return {}
        if not isinstance(specs, dict):
            raise DomainError(f"'{field}' must be an object, e.g. {{\"vram_gb\": 16}}.", field=field)
        fields = {f.key: f for f in product_type.all_spec_fields()}
        unknown = sorted(set(specs) - set(fields))
        if unknown:
            raise DomainError(
                f"{product_type.name} has no spec field {unknown}.", field=field, allowed=sorted(fields)
            )
        checked = {}
        for key, value in specs.items():
            if value in (None, ""):
                continue
            try:
                checked[key] = spec_json(fields[key].parse(value))
            except DomainError as e:
                raise DomainError(e.message, **{**e.details, "field": f"{field}.{key}"}) from None
        return checked

    def check_variant(self, product: Product, variant, exclude_code: str | None = None) -> dict:
        """Check a SKU's variant: spec values of the product's type, and different from every other active SKU's.

        One SKU needs no variant. Once a product has two, each must say what sets it apart (16GB vs 32GB),
        so shoppers and the spec filters can tell them apart.
        """
        checked = self.check_specs(product.product_type, variant, field="variant")
        siblings = [s for s in product.skus.filter(is_active=True) if s.code != exclude_code]
        if not siblings:
            return checked
        if not checked:
            raise DomainError(
                f"{product.name} already has SKU {siblings[0].code}. Give this one a variant that sets it apart, "
                f"e.g. {{\"capacity_gb\": 32}}.", field="variant",
            )
        for other in siblings:
            if not other.variant:
                raise DomainError(
                    f"SKU {other.code} has no variant, so the two could not be told apart. "
                    f"Give it one first with PATCH /api/skus/{other.code}/.", field="variant",
                )
            if self.check_specs(product.product_type, other.variant, field="variant") == checked:
                raise Conflict(f"SKU {other.code} already has the variant {checked}.", field="variant")
        return checked

    # ---- ProductCatalogue contract (Orders module sees sellable SKUs only)
    def get_sku(self, code: str) -> SkuDTO:
        sku = self._products.get_sku(code)
        if not sku.is_sellable:
            raise NotFound(f"SKU '{code}' is not available for sale.")
        return _to_dto(sku)

    def search(self, query: CatalogueQuery) -> list[SkuDTO]:
        return [_to_dto(sku) for sku in self._products.search(query, active=True)]

    def product_types(self) -> list[ProductTypeDTO]:
        return [_type_dto(t) for t in self._products.types()]

    def brands(self) -> list[str]:
        return [b.name for b in self._products.brands() if b.is_active]

    # ---- private
    def _type(self, slug: str | None, field: str = "type_slug") -> ProductType:
        if not slug:
            raise DomainError(f"'{field}' is required.", field=field)
        try:
            return self._products.get_type(str(slug).strip().lower())
        except NotFound:
            raise DomainError(f"Unknown product type '{slug}'.", field=field) from None

    def _brand(self, name: str) -> Brand:
        try:
            return self._products.get_brand(name)
        except NotFound:
            raise DomainError(f"Unknown brand '{name}'. Add it first with POST /api/brands/.", field="brand") from None
