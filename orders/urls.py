"""Orders API routes, under /api/ beside Inventory's. Views get their services from the container."""
from django.urls import path

from . import container
from .views import CustomerViews, FulfilmentViews, OrdersDashboardView, OrderViews, ReturnViews, ShippingViews, ShopViews
from .views.base import route

customers = CustomerViews(container.customers(), container.notifications())
shop = ShopViews(container.checkout(), container.customers())
orders = OrderViews(container.orders(), container.customers())
fulfilment = FulfilmentViews(container.fulfilment())
shipping = ShippingViews(container.shipping())
returns = ReturnViews(container.returns(), container.customers())
dashboard = OrdersDashboardView(container.reports())

urlpatterns = [
    # F1 customers
    path("customers/register/", route(POST=customers.register)),
    path("customers/me/", route(GET=customers.me, PATCH=customers.edit_me)),
    path("customers/me/close/", route(POST=customers.close_me)),
    path("customers/me/addresses/", route(POST=customers.add_address)),
    path("customers/me/addresses/<int:address_id>/", route(PATCH=customers.edit_address, DELETE=customers.remove_address)),
    path("customers/me/addresses/<int:address_id>/default/", route(POST=customers.default_address)),
    path("customers/me/preferences/", route(GET=customers.preferences, PUT=customers.set_preferences)),
    path("customers/me/notifications/", route(GET=customers.my_notifications)),
    path("customers/", route(GET=customers.find)),
    path("customers/walk-in/", route(POST=customers.walk_in)),
    path("customers/<str:customer_id>/", route(GET=customers.detail)),
    path("customers/<str:customer_id>/addresses/", route(POST=customers.add_address_for)),
    # F2 shop and checkout
    path("shop/catalogue/", route(GET=shop.search)),
    path("shop/product-types/", route(GET=shop.product_types)),
    path("shop/brands/", route(GET=shop.brands)),
    path("shop/basket/", route(GET=shop.basket)),
    path("shop/basket/lines/", route(POST=shop.add_line)),
    path("shop/basket/lines/<str:sku_code>/", route(PATCH=shop.set_line, DELETE=shop.remove_line)),
    path("shop/checkout/", route(POST=shop.checkout_order)),
    path("shop/in-store/quote/", route(POST=shop.quote_in_store)),
    path("shop/in-store/orders/", route(POST=shop.place_in_store)),
    # F3 orders
    path("orders/", route(GET=orders.list)),
    path("orders/<str:order_no>/", route(GET=orders.detail)),
    path("orders/<str:order_no>/cancel/", route(POST=orders.cancel)),
    path("orders/<str:order_no>/lines/<int:line_no>/cancel/", route(POST=orders.cancel_line)),
    # F4 pick and pack
    path("pick-queue/", route(GET=fulfilment.pick_queue)),
    path("pick-lists/", route(POST=fulfilment.create_pick_list)),
    path("pick-lists/<int:pick_list_id>/", route(GET=fulfilment.pick_list)),
    path("pick-lines/<int:pick_line_id>/confirm/", route(POST=fulfilment.confirm_pick)),
    path("pick-lines/<int:pick_line_id>/short/", route(POST=fulfilment.report_short)),
    path("pick-lines/<int:pick_line_id>/put-back/", route(POST=fulfilment.confirm_put_back)),
    path("put-backs/", route(GET=fulfilment.put_backs)),
    path("orders/<str:order_no>/parcels/", route(POST=fulfilment.pack)),
    # F5 shipping
    path("couriers/", route(GET=shipping.couriers)),
    path("couriers/<str:courier_code>/outage/", route(POST=shipping.outage)),
    path("parcels/<int:parcel_id>/", route(GET=shipping.parcel)),
    path("parcels/<int:parcel_id>/couriers/", route(GET=shipping.suggest)),
    path("parcels/<int:parcel_id>/book/", route(POST=shipping.book)),
    path("parcels/<int:parcel_id>/collected/", route(POST=shipping.collected)),
    path("tracking/", route(POST=shipping.tracking)),
    path("late-orders/flag/", route(POST=shipping.flag_late)),
    # F6 notifications (staff view)
    path("notifications/", route(GET=customers.notification_log)),
    path("notifications/digests/", route(POST=customers.send_digests)),
    # F7 returns and refunds
    path("returns/", route(GET=returns.list, POST=returns.request_return)),
    path("returns/reprice-queue/", route(GET=returns.reprice_queue)),
    path("returns/<str:return_no>/", route(GET=returns.detail)),
    path("return-lines/<int:line_id>/receive/", route(POST=returns.receive)),
    path("return-lines/<int:line_id>/inspect/", route(POST=returns.inspect)),
    path("return-lines/<int:line_id>/unfit/", route(POST=returns.unfit)),
    path("return-lines/<int:line_id>/refund/", route(POST=returns.refund)),
    path("return-lines/<int:line_id>/repackage/", route(POST=returns.repackage)),
    path("return-lines/<int:line_id>/restock/", route(POST=returns.restock)),
    path("refunds/<int:refund_id>/approve/", route(POST=returns.approve_refund)),
    path("refunds/<int:refund_id>/retry/", route(POST=returns.retry_refund)),
    # F8 dashboard and reports
    path("orders-dashboard/", route(GET=dashboard.dashboard)),
    path("orders-reports/<str:name>/", route(GET=dashboard.report)),
    path("orders-reports/<str:name>/csv/", route(GET=dashboard.export_csv)),
]

# Answer with or without the trailing slash (see inventory/urls.py).
urlpatterns += [path(str(p.pattern).rstrip("/"), p.callback) for p in list(urlpatterns)]
