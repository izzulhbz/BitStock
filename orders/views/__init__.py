from .customers import CustomerViews
from .dashboard import OrdersDashboardView
from .fulfilment import FulfilmentViews, ShippingViews
from .orders import OrderViews
from .returns import ReturnViews
from .shop import ShopViews

__all__ = ["CustomerViews", "FulfilmentViews", "OrderViews", "OrdersDashboardView", "ReturnViews", "ShippingViews", "ShopViews"]
