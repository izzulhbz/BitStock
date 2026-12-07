"""Fixed-window rate limits kept in Django's cache (settings.RATE_LIMITS, settings.CACHES).

A limit is a number of attempts per window for one key, e.g. failed sign-ins for one email.
Once the count reaches the limit, the key is blocked until its window ends.
"""
import time

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest

from .errors import DomainError


class RateLimited(DomainError):
    status = 429

    def __init__(self, message: str, retry_after: int):
        super().__init__(message, retry_after=retry_after)
        self.retry_after = retry_after


def client_ip(request: HttpRequest) -> str:
    # Behind the production Nginx, REMOTE_ADDR is Nginx itself. Nginx passes the visitor's address in
    # X-Real-IP and overwrites any value the visitor sent, so the header is trusted only when
    # settings.BEHIND_PROXY says the app is reachable through that proxy alone.
    if getattr(settings, "BEHIND_PROXY", False):
        real_ip = request.META.get("HTTP_X_REAL_IP", "").strip()
        if real_ip:
            return real_ip
    return request.META.get("REMOTE_ADDR") or "unknown"


def _keys(name: str, ident: str) -> tuple[str, str]:
    key = f"rl:{name}:{ident.strip().lower()}"
    return key, key + ":ends"


def _enabled() -> bool:
    return getattr(settings, "RATE_LIMIT_ENABLED", True)


def retry_after(name: str, ident: str) -> int:
    """Seconds until the key may try again; 0 if it is not blocked."""
    if not _enabled():
        return 0
    limit, _ = settings.RATE_LIMITS[name]
    count_key, ends_key = _keys(name, ident)
    if cache.get(count_key, 0) < limit:
        return 0
    return max(1, int(cache.get(ends_key, time.time()) - time.time()))


def hit(name: str, ident: str) -> None:
    """Count one attempt against the key."""
    if not _enabled():
        return
    _, window = settings.RATE_LIMITS[name]
    count_key, ends_key = _keys(name, ident)
    if cache.add(count_key, 0, window):   # first attempt in a new window
        cache.set(ends_key, time.time() + window, window)
    try:
        cache.incr(count_key)
    except ValueError:                    # expired between add and incr
        cache.set(count_key, 1, window)
        cache.set(ends_key, time.time() + window, window)


def reset(name: str, ident: str) -> None:
    cache.delete_many(list(_keys(name, ident)))


def wait_text(seconds: int) -> str:
    minutes = -(-seconds // 60)
    return f"{minutes} minute{'s' if minutes != 1 else ''}"
