"""JSON API plumbing shared by both modules: auth, roles, routing, input parsing, errors."""
import base64
import binascii
import json
from functools import wraps

from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.http import HttpRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from contracts import CatalogueQuery

from . import ratelimit
from .errors import DomainError
from .roles import STAFF_ROLES


# ---------------------------------------------------------------- responses
def ok(data, status: int = 200) -> JsonResponse:
    return JsonResponse(data, status=status, safe=False)


def error(status: int, message: str, **details) -> JsonResponse:
    return JsonResponse({"error": message, **details}, status=status)


# ---------------------------------------------------------------- auth
def _basic_auth_user(request: HttpRequest):
    """The user named by the Basic auth header, or None. Raises RateLimited while sign-ins are blocked.

    Every request carries the credentials, so failed attempts are counted here: per email or username
    (guessing one account's password) and per IP address (trying many accounts).
    """
    header = request.META.get("HTTP_AUTHORIZATION", "")
    if not header.lower().startswith("basic "):
        return None
    try:
        decoded = base64.b64decode(header.split(" ", 1)[1]).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        return None
    username, _, password = decoded.partition(":")
    ip = ratelimit.client_ip(request)
    wait = max(ratelimit.retry_after("login_user", username), ratelimit.retry_after("login_ip", ip))
    if wait:
        raise ratelimit.RateLimited(
            f"Too many sign-in attempts. Try again in {ratelimit.wait_text(wait)}.", retry_after=wait)
    user = authenticate(request, username=username, password=password)
    if user is None:
        ratelimit.hit("login_user", username)
        ratelimit.hit("login_ip", ip)
    else:
        ratelimit.reset("login_user", username)
    return user


def _rate_limited(exc) -> JsonResponse:
    response = error(429, exc.message, retry_after=exc.retry_after)
    response["Retry-After"] = str(exc.retry_after)
    return response


def roles_of(user) -> set[str]:
    if user.is_superuser:
        return set(STAFF_ROLES)
    return set(user.groups.values_list("name", flat=True))


def api(*roles: str, public: bool = False):
    """Authenticate with HTTP Basic auth (or an admin session), check roles, map errors to JSON.

    With public=True the caller may be anonymous (request.user is then AnonymousUser).
    Otherwise the caller needs at least one of the given roles.
    """
    if not roles and not public:
        raise ValueError("api() needs at least one role, or public=True.")

    def decorator(handler):
        @wraps(handler)
        def wrapper(self, request: HttpRequest, *args, **kwargs):
            try:
                user = request.user if request.user.is_authenticated else _basic_auth_user(request)
            except ratelimit.RateLimited as exc:
                return _rate_limited(exc)
            if not public:
                if user is None or not user.is_active:
                    response = error(401, "Authentication required. Use HTTP Basic auth.")
                    response["WWW-Authenticate"] = 'Basic realm="BitStock"'
                    return response
                if not roles_of(user) & set(roles):
                    return error(403, f"This action needs the role: {' or '.join(roles)}.")
                request.user = user
            elif user is not None and user.is_active:
                request.user = user
            try:
                return handler(self, request, *args, **kwargs)
            except ratelimit.RateLimited as exc:
                return _rate_limited(exc)
            except DomainError as exc:
                return error(exc.status, exc.message, **exc.details)
            except ValidationError as exc:
                fields = exc.message_dict if hasattr(exc, "error_dict") else {"__all__": exc.messages}
                return error(400, "Validation failed.", fields=fields)
            except IntegrityError as exc:
                return error(409, "The change conflicts with existing data.", detail=str(exc))

        return wrapper

    return decorator


def route(**handlers):
    """One URL, several HTTP methods: route(GET=views.list, POST=views.create)."""

    @csrf_exempt  # Basic auth, not cookies, so CSRF does not apply
    def view(request: HttpRequest, *args, **kwargs):
        handler = handlers.get(request.method)
        if handler is None:
            response = error(405, f"Method {request.method} not allowed.")
            response["Allow"] = ", ".join(handlers)
            return response
        return handler(request, *args, **kwargs)

    return view


# ---------------------------------------------------------------- input
def body(request: HttpRequest) -> dict:
    if not request.body:
        return {}
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError as exc:
        raise DomainError(f"Body is not valid JSON: {exc.msg}.") from None
    if not isinstance(data, dict):
        raise DomainError("Body must be a JSON object.")
    return data


_MISSING = object()


def get_str(data: dict, name: str, required: bool = True, default=None) -> str | None:
    value = data.get(name, _MISSING)
    if value is _MISSING or value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise DomainError(f"'{name}' is required.", field=name)
        return default
    if not isinstance(value, str):
        raise DomainError(f"'{name}' must be a string.", field=name)
    return value.strip()


def get_int(data: dict, name: str, required: bool = True, default=None, min_value: int | None = None) -> int | None:
    value = data.get(name, _MISSING)
    if value is _MISSING or value is None:
        if required:
            raise DomainError(f"'{name}' is required.", field=name)
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise DomainError(f"'{name}' must be a whole number.", field=name)
    if min_value is not None and value < min_value:
        raise DomainError(f"'{name}' must be at least {min_value}.", field=name)
    return value


def get_number(data: dict, name: str, required: bool = True, default=None):
    value = data.get(name, _MISSING)
    if value is _MISSING or value is None:
        if required:
            raise DomainError(f"'{name}' is required.", field=name)
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise DomainError(f"'{name}' must be a number.", field=name)
    return value


def get_bool(data: dict, name: str, default: bool = False) -> bool:
    value = data.get(name, default)
    if not isinstance(value, bool):
        raise DomainError(f"'{name}' must be true or false.", field=name)
    return value


def get_list(data: dict, name: str, required: bool = True) -> list | None:
    value = data.get(name)
    if value is None:
        if required:
            raise DomainError(f"'{name}' is required.", field=name)
        return None
    if not isinstance(value, list):
        raise DomainError(f"'{name}' must be a list.", field=name)
    return value


def query_bool(request: HttpRequest, name: str) -> bool | None:
    value = request.GET.get(name)
    if value is None or value == "":
        return None
    return value.lower() in {"1", "true", "yes"}


def query_int(request: HttpRequest, name: str, default: int | None = None) -> int | None:
    value = request.GET.get(name)
    if value in (None, ""):
        return default
    try:
        return int(value)
    except ValueError:
        raise DomainError(f"Query parameter '{name}' must be a whole number.", field=name) from None


def only(data: dict, allowed: set[str]) -> dict:
    """Keep the editable fields of a PATCH body; reject anything else."""
    unknown = set(data) - allowed
    if unknown:
        raise DomainError(f"Unknown or read-only fields: {sorted(unknown)}.", allowed=sorted(allowed))
    return data


def catalogue_query(request: HttpRequest) -> CatalogueQuery:
    """?q=&type=&brand=&spec.<key>=a,b  ->  CatalogueQuery. A spec key may repeat or list values with commas."""
    params = request.GET
    specs = {}
    for name in params:
        if name.startswith("spec.") and len(name) > 5:
            values = [v.strip() for raw in params.getlist(name) for v in raw.split(",") if v.strip()]
            if values:
                specs[name[5:]] = values
    return CatalogueQuery(
        text=(params.get("q") or "").strip(),
        type_slug=(params.get("type") or "").strip().lower() or None,
        brand=(params.get("brand") or "").strip() or None,
        specs=specs,
    )
