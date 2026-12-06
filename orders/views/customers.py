"""F1 Customer accounts and F6 notification preferences."""
from common import ratelimit
from common.roles import CUSTOMER

from ..services import CustomerService, NotificationService
from . import serializers as s
from .base import OPS, SALES, STAFF, api, body, get_list, get_str, ok


class CustomerViews:
    def __init__(self, customers: CustomerService, notifications: NotificationService) -> None:
        self.customers = customers
        self.notifications = notifications

    # ---- customer's own account
    @api(public=True)
    def register(self, request):
        # Every attempt counts, so a script cannot open accounts (or probe which emails exist) in bulk.
        ip = ratelimit.client_ip(request)
        wait = ratelimit.retry_after("register_ip", ip)
        if wait:
            raise ratelimit.RateLimited(
                f"Too many accounts created from this network. Try again in {ratelimit.wait_text(wait)}.",
                retry_after=wait)
        ratelimit.hit("register_ip", ip)
        data = body(request)
        customer = self.customers.register(
            get_str(data, "name"), get_str(data, "email"), get_str(data, "phone"), get_str(data, "password"),
            data.get("address"),
        )
        return ok(s.customer(customer, detail=True), status=201)

    @api(CUSTOMER)
    def me(self, request):
        return ok(s.customer(self.customers.for_user(request.user), detail=True))

    @api(CUSTOMER)
    def edit_me(self, request):
        data = body(request)
        customer = self.customers.update(
            self.customers.for_user(request.user), get_str(data, "name", required=False), get_str(data, "phone", required=False)
        )
        return ok(s.customer(customer, detail=True))

    @api(CUSTOMER)
    def close_me(self, request):
        return ok(s.customer(self.customers.close(self.customers.for_user(request.user))))

    @api(CUSTOMER)
    def add_address(self, request):
        address = self.customers.add_address(self.customers.for_user(request.user), body(request))
        return ok(s.address(address), status=201)

    @api(CUSTOMER)
    def edit_address(self, request, address_id: int):
        address = self.customers.edit_address(self.customers.for_user(request.user), address_id, body(request))
        return ok(s.address(address))

    @api(CUSTOMER)
    def remove_address(self, request, address_id: int):
        self.customers.remove_address(self.customers.for_user(request.user), address_id)
        return ok({"deleted": address_id})

    @api(CUSTOMER)
    def default_address(self, request, address_id: int):
        return ok(s.address(self.customers.set_default_address(self.customers.for_user(request.user), address_id)))

    @api(CUSTOMER)
    def preferences(self, request):
        return ok(s.preferences(self.customers.preferences(self.customers.for_user(request.user))))

    @api(CUSTOMER)
    def set_preferences(self, request):
        data = body(request)
        prefs = self.customers.set_preferences(
            self.customers.for_user(request.user),
            channels=get_list(data, "channels", required=False),
            events=get_list(data, "events", required=False),
            frequency=get_str(data, "frequency", required=False),
        )
        return ok(s.preferences(prefs))

    @api(CUSTOMER)
    def my_notifications(self, request):
        return ok([s.notification(n) for n in self.notifications.recent(self.customers.for_user(request.user))])

    # ---- staff
    @api(*STAFF)
    def find(self, request):
        return ok([s.customer(c) for c in self.customers.find(request.GET.get("q", ""))])

    @api(*STAFF)
    def detail(self, request, customer_id: str):
        return ok(s.customer(self.customers.get(customer_id), detail=True))

    @api(*SALES)
    def walk_in(self, request):
        data = body(request)
        customer = self.customers.create_walk_in(
            get_str(data, "name"), get_str(data, "email", required=False), get_str(data, "phone", required=False),
            request.user,
        )
        return ok(s.customer(customer, detail=True), status=201)

    @api(*SALES)
    def add_address_for(self, request, customer_id: str):
        """Sales Staff record a delivery address for an in-store customer."""
        address = self.customers.add_address(self.customers.get(customer_id), body(request))
        return ok(s.address(address), status=201)

    @api(*OPS)
    def notification_log(self, request):
        customer_id = request.GET.get("customer_id")
        customer = self.customers.get(customer_id) if customer_id else None
        return ok([s.notification(n) for n in self.notifications.recent(customer)])

    @api(*OPS)
    def send_digests(self, request):
        return ok({"digests_sent": self.notifications.send_digests()})
