"""Django settings for the BitStock warehouse backend.

Values come from environment variables, loaded from a local `.env` file
(see `.env.example`).
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-me")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]

if not DEBUG and SECRET_KEY.startswith("dev-only"):
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY to a long random value when DJANGO_DEBUG is false.")

# Production runs behind Nginx (docker-compose.prod.yml), the only way in. Nginx sets X-Real-IP and
# X-Forwarded-Proto on every request, overwriting what the visitor sent, so they can be trusted.
BEHIND_PROXY = env_bool("DJANGO_BEHIND_PROXY", False)
if BEHIND_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# HTTPS-only cookies for the admin; turn on once the site has its certificate.
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", False)
# The admin's login form posts back to the site: list its https:// address here.
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "inventory",
    "orders",
    "mcp_server",
    "assistant",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# MySQL 8 by default. DB_ENGINE=sqlite is a fallback for quick runs without Docker.
if os.getenv("DB_ENGINE", "mysql").lower() == "sqlite":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.getenv("DB_NAME", "bitstock"),
            "USER": os.getenv("DB_USER", "bitstock_app"),
            "PASSWORD": os.getenv("DB_PASSWORD", ""),
            "HOST": os.getenv("DB_HOST", "127.0.0.1"),
            "PORT": os.getenv("DB_PORT", "3307"),
            "OPTIONS": {"charset": "utf8mb4", "init_command": "SET sql_mode='STRICT_TRANS_TABLES'"},
            "TEST": {"NAME": "test_bitstock", "CHARSET": "utf8mb4"},
        }
    }

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128  # long enough for passphrases; caps the work a single hash can be made to do
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": PASSWORD_MIN_LENGTH}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Rate limits: (attempts, window in seconds), counted in the cache below.
# One process (runserver) shares an in-memory cache; with several workers, point CACHES at Redis or
# Memcached so they share counts.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "bitstock"}}
RATE_LIMITS = {
    "login_user": (5, 15 * 60),     # failed sign-ins for one email or username
    "login_ip": (20, 15 * 60),      # failed sign-ins from one IP address, any account
    "register_ip": (5, 60 * 60),    # new accounts from one IP address
    "assistant_user": (30, 60 * 60),  # questions to the assistant from one user: each one is billed
    "assistant_all": (100, 60 * 60),  # and from everyone together
}
# Off while the test runner runs (tests share one cache and one IP); the rate-limit tests switch it on.
import sys  # noqa: E402
RATE_LIMIT_ENABLED = env_bool("RATE_LIMIT_ENABLED", "test" not in sys.argv[1:2])

LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Asia/Singapore"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"  # collectstatic puts the admin's files here; Nginx serves them
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Inventory settings
# BitStock keeps all stock in one warehouse, recorded under this one location code. The zone-aisle-
# shelf-bin format is kept so separate bins can be brought back later without changing the data model.
INVENTORY_WAREHOUSE_LOCATION = os.getenv("INVENTORY_WAREHOUSE_LOCATION", "WH-01-01-A")
INVENTORY_SLOW_MOVING_DAYS = int(os.getenv("INVENTORY_SLOW_MOVING_DAYS", "90"))

# Orders settings
ORDERS_GST_RATE = os.getenv("ORDERS_GST_RATE", "0.09")  # Singapore GST
ORDERS_REFUND_APPROVAL_LIMIT = os.getenv("ORDERS_REFUND_APPROVAL_LIMIT", "500")  # BR-06, S$
ORDERS_RETURN_WINDOW_DAYS = int(os.getenv("ORDERS_RETURN_WINDOW_DAYS", "30"))  # BR-05
ORDERS_NEXT_DAY_CUTOFF_HOUR = int(os.getenv("ORDERS_NEXT_DAY_CUTOFF_HOUR", "14"))  # BR-04, Singapore time

# Staff assistant. Without a key the rest of the site works and the assistant is shown as not set up.
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
ASSISTANT_MODEL = os.getenv("ASSISTANT_MODEL", "").strip() or "claude-opus-5-5"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "inventory": {"handlers": ["console"], "level": "INFO"},
        "orders": {"handlers": ["console"], "level": "INFO"},
        "mcp_server": {"handlers": ["console"], "level": "INFO"},
        "assistant": {"handlers": ["console"], "level": "INFO"},
    },
}
