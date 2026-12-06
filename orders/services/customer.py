"""F1 Customer accounts."""
from django.contrib.auth.password_validation import validate_password
from django.db import transaction

from common.errors import Conflict, DomainError, NotFound

from ..models import Address, Customer, NotificationPreference
from ..repositories import CustomerRepository


class CustomerService:
    def __init__(self, customers: CustomerRepository) -> None:
        self._customers = customers

    # ---- lookups
    def get(self, customer_id: str) -> Customer:
        return self._customers.get(customer_id)

    def for_user(self, user) -> Customer:
        customer = self._customers.for_user(user)
        if customer is None:
            raise NotFound("This login has no customer account.")
        return customer

    def find(self, text: str) -> list[Customer]:
        """FR-CU-05: by customer ID, email or phone (or part of the name)."""
        return self._customers.find(text)

    # ---- registration
    def register(self, name: str, email: str, phone: str, password: str, address: dict,
                 check_password: bool = True) -> Customer:
        """FR-CU-01, FR-CU-02. check_password=False only for demo data."""
        email = self._clean_email(email)
        if not phone:
            raise DomainError("'phone' is required.", field="phone")
        if self._customers.email_taken(email):
            raise Conflict("An account with this email already exists.", field="email")
        if check_password:
            validate_password(password)
        with transaction.atomic():
            user = self._customers.create_login(email, password)
            customer = Customer(user=user, name=name, email=email, phone=phone)
            self._customers.save(customer)
            self._add_address(customer, address, make_default=True)
            self._customers.save(NotificationPreference(customer=customer))
        return customer

    def create_walk_in(self, name: str, email: str | None, phone: str | None, staff) -> Customer:
        """FR-CU-03: a name and either an email or a phone number."""
        if not email and not phone:
            raise DomainError("Give an email or a phone number.", field="email")
        email = self._clean_email(email) if email else None
        if email and self._customers.email_taken(email):
            raise Conflict("A customer with this email already exists. Look them up instead.", field="email")
        with transaction.atomic():
            customer = Customer(name=name, email=email, phone=phone or "", created_by=staff)
            self._customers.save(customer)
            self._customers.save(NotificationPreference(customer=customer))
        return customer

    def update(self, customer: Customer, name: str | None = None, phone: str | None = None) -> Customer:
        if name is not None:
            customer.name = name
        if phone is not None:
            customer.phone = phone
        self._customers.save(customer)
        return customer

    def close(self, customer: Customer) -> Customer:
        """FR-CU-06: no new orders; history is kept."""
        customer.close()
        self._customers.save(customer)
        return customer

    # ---- addresses (FR-CU-04)
    def add_address(self, customer: Customer, data: dict) -> Address:
        with transaction.atomic():
            return self._add_address(customer, data, make_default=data.get("is_default") or not customer.addresses.exists())

    def edit_address(self, customer: Customer, address_id: int, data: dict) -> Address:
        address = self._customers.get_address(customer, address_id)
        for name in ("line1", "line2", "postal_code"):
            if name in data:
                setattr(address, name, (data[name] or "").strip())
        with transaction.atomic():
            self._customers.save(address)
            if data.get("is_default"):
                self._make_default(customer, address)
        return address

    def remove_address(self, customer: Customer, address_id: int) -> None:
        address = self._customers.get_address(customer, address_id)
        with transaction.atomic():
            self._customers.delete(address)
            if address.is_default:
                successor = customer.addresses.first()
                if successor:
                    self._make_default(customer, successor)

    def set_default_address(self, customer: Customer, address_id: int) -> Address:
        address = self._customers.get_address(customer, address_id)
        with transaction.atomic():
            self._make_default(customer, address)
        return address

    # ---- notification preferences (FR-NT-01..03)
    def preferences(self, customer: Customer) -> NotificationPreference:
        return self._customers.preferences(customer)

    def set_preferences(self, customer: Customer, channels=None, events=None, frequency=None) -> NotificationPreference:
        prefs = self._customers.preferences(customer)
        prefs.update(channels=channels, events=events, frequency=frequency)
        self._customers.save(prefs)
        return prefs

    # ---- private
    def _add_address(self, customer: Customer, data: dict, make_default: bool) -> Address:
        if not isinstance(data, dict):
            raise DomainError("'address' must be an object with line1 and postal_code.", field="address")
        address = Address(
            customer=customer,
            line1=(data.get("line1") or "").strip(),
            line2=(data.get("line2") or "").strip(),
            postal_code=str(data.get("postal_code") or "").strip(),
        )
        self._customers.save(address)
        if make_default:
            self._make_default(customer, address)
        return address

    def _make_default(self, customer: Customer, address: Address) -> None:
        for other in customer.addresses.exclude(pk=address.pk).filter(is_default=True):
            other.is_default = False
            self._customers.save(other)
        address.is_default = True
        self._customers.save(address)

    @staticmethod
    def _clean_email(email: str | None) -> str:
        email = (email or "").strip().lower()
        if not email or "@" not in email:
            raise DomainError("A valid 'email' is required.", field="email")
        return email
