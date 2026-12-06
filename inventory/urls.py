"""API routes. Views get their service from the composition root (container)."""
from django.urls import path

from . import container
from .views import (
    AdjustmentViews,
    DashboardView,
    OrdersSimViews,
    ProductViews,
    PurchaseOrderViews,
    ReceivingViews,
    StockViews,
    SupplierViews,
)
from .views.base import api, ok, roles_of, route

products = ProductViews(container.catalogue())
stock = StockViews(container.stock())
receiving = ReceivingViews(container.receiving())
adjustments = AdjustmentViews(container.adjustments())
suppliers = SupplierViews(container.suppliers())
purchase_orders = PurchaseOrderViews(container.restock())
dashboard = DashboardView(container.reports())
orders_sim = OrdersSimViews(
    container.catalogue(), container.reservations(), container.reservations(), container.orders_listener()
)


class MeView:
    @api()
    def me(self, request):
        return ok({"username": request.user.username, "roles": sorted(roles_of(request.user))})


me = MeView()

urlpatterns = [
    path("me/", route(GET=me.me)),
    # F1 catalogue
    path("products/", route(GET=products.list, POST=products.create)),
    path("product-types/", route(GET=products.product_types, POST=products.create_type)),
    path("brands/", route(GET=products.brands, POST=products.create_brand)),
    path(
        "products/<int:product_id>/",
        route(GET=products.product_detail, PATCH=products.edit_product),
    ),
    path("products/<int:product_id>/deactivate/", route(POST=products.deactivate_product)),
    path("products/<int:product_id>/skus/", route(POST=products.add_sku)),
    path("skus/<str:code>/", route(GET=products.detail, PATCH=products.edit)),
    path("skus/<str:code>/deactivate/", route(POST=products.deactivate)),
    # F2 stock
    path("skus/<str:code>/stock/", route(GET=stock.sku_stock)),
    path("skus/<str:code>/movements/", route(GET=stock.history)),
    path("skus/<str:code>/suppliers/", route(GET=purchase_orders.supplier_options)),
    path("stock-units/<str:unit_ref>/quarantine/", route(POST=stock.quarantine)),
    # F3 receiving and moves
    path("purchase-orders/<int:po_id>/receive/", route(POST=receiving.receive)),
    path("stock-units/<str:unit_ref>/move/", route(POST=receiving.move)),
    # F4 adjustments and cycle counts
    path("stock-units/<str:unit_ref>/adjust/", route(POST=adjustments.adjust)),
    path("cycle-counts/", route(POST=adjustments.start_count)),
    path("cycle-counts/<int:count_id>/", route(GET=adjustments.count_detail)),
    path("cycle-counts/<int:count_id>/lines/", route(POST=adjustments.record_count)),
    path("cycle-counts/<int:count_id>/submit/", route(POST=adjustments.submit_count)),
    path("cycle-counts/<int:count_id>/approve/", route(POST=adjustments.approve_count)),
    # F5 suppliers
    path("suppliers/", route(GET=suppliers.list, POST=suppliers.create)),
    path("suppliers/<int:supplier_id>/", route(GET=suppliers.detail, PATCH=suppliers.edit, DELETE=suppliers.delete)),
    path("suppliers/<int:supplier_id>/deactivate/", route(POST=suppliers.deactivate)),
    path("suppliers/<int:supplier_id>/reactivate/", route(POST=suppliers.reactivate)),
    path("suppliers/<int:supplier_id>/skus/", route(POST=suppliers.link_sku)),
    path("suppliers/<int:supplier_id>/skus/<str:code>/", route(DELETE=suppliers.unlink_sku)),
    path("suppliers/<int:supplier_id>/skus/<str:code>/preferred/", route(POST=suppliers.set_preferred)),
    # F6 restock and purchase orders
    path("purchase-orders/", route(GET=purchase_orders.list, POST=purchase_orders.create)),
    path("purchase-orders/low-stock/", route(GET=purchase_orders.low_stock)),
    path("purchase-orders/suggest/", route(POST=purchase_orders.suggest)),
    path("purchase-orders/<int:po_id>/", route(GET=purchase_orders.detail)),
    path("purchase-orders/<int:po_id>/approve/", route(POST=purchase_orders.approve)),
    path("purchase-orders/<int:po_id>/send/", route(POST=purchase_orders.send)),
    path("purchase-orders/<int:po_id>/cancel/", route(POST=purchase_orders.cancel)),
    # F8 dashboard and reports
    path("dashboard/", route(GET=dashboard.dashboard)),
    path("reports/<str:name>/", route(GET=dashboard.report)),
    path("reports/<str:name>/csv/", route(GET=dashboard.export_csv)),
    # F7 contracts, called as the Orders module would
    path("orders-sim/catalogue/", route(GET=orders_sim.search)),
    path("orders-sim/catalogue/<str:code>/", route(GET=orders_sim.get_sku)),
    path("orders-sim/available/<str:code>/", route(GET=orders_sim.available)),
    path("orders-sim/reservations/", route(POST=orders_sim.reserve)),
    path("orders-sim/reservations/<str:ref>/release/", route(POST=orders_sim.release)),
    path("orders-sim/reservations/<str:ref>/commit/", route(POST=orders_sim.commit)),
    path("orders-sim/reservations/<str:ref>/allocations/", route(GET=orders_sim.allocations)),
    path("orders-sim/returns/<str:unit_ref>/restock/", route(POST=orders_sim.restock)),
    path("orders-sim/returns/<str:unit_ref>/write-off/", route(POST=orders_sim.write_off)),
    path("orders-sim/events/", route(GET=orders_sim.events)),
]

# Accept every URL with or without the trailing slash. Answering directly (instead of
# Django's redirect to the slashed URL) matters because clients such as Postman drop
# the Authorization header when they follow a redirect.
urlpatterns += [path(str(p.pattern).rstrip("/"), p.callback) for p in list(urlpatterns)]
