from django.contrib import admin

from .models import (
    BatchStock,
    CycleCount,
    Product,
    PurchaseOrder,
    Reservation,
    SerialisedStock,
    Sku,
    StockMovement,
    Supplier,
    SupplierSku,
)

for model in (Product, Sku, BatchStock, SerialisedStock, Reservation, CycleCount, Supplier, SupplierSku, PurchaseOrder):
    admin.site.register(model)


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
