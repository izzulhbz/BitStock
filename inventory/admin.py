from django.contrib import admin

from .models import (
    BatchStock,
    Brand,
    CycleCount,
    Product,
    ProductType,
    PurchaseOrder,
    Reservation,
    SerialisedStock,
    Sku,
    SpecField,
    StockMovement,
    Supplier,
    SupplierSku,
)

for model in (Brand, Product, Sku, BatchStock, SerialisedStock, Reservation, CycleCount, Supplier, SupplierSku, PurchaseOrder):
    admin.site.register(model)



class SpecFieldInline(admin.TabularInline):
    model = SpecField
    extra = 0


@admin.register(ProductType)
class ProductTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "parent", "sort_order")
    inlines = [SpecFieldInline]


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    """The audit log is read-only, even in the admin (FR-SA-05)."""

    list_display = ("at", "sku", "type", "qty_change", "reason", "user", "location_code")
    list_filter = ("type", "reason")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
