from django.apps import AppConfig


class OrdersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "orders"

    def ready(self) -> None:
        # Subscribe Orders to Inventory's stock events (back-orders, FR-NT-06).
        from . import container

        container.wire_stock_events()
