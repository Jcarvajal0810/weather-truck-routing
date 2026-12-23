"""Settings. Everything that changes between environments comes from env vars,
and a missing one stops the start-up instead of failing on the first request."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.partition("=")
        if separator and not name.lstrip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def _list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


_load_dotenv(BASE_DIR / ".env")

DEBUG = os.environ.get("DEBUG", "false").lower() == "true"

TRIPS_PROVIDER = os.environ.get("TRIPS_PROVIDER", "live")
TOMTOM_API_KEY = os.environ.get("TOMTOM_API_KEY", "")
if TRIPS_PROVIDER not in {"live", "demo"}:
    raise ImproperlyConfigured("TRIPS_PROVIDER must be 'live' or 'demo'.")
if TRIPS_PROVIDER == "live" and not TOMTOM_API_KEY:
    raise ImproperlyConfigured(
        "TOMTOM_API_KEY is missing. Set it in backend/.env, or use TRIPS_PROVIDER=demo."
    )

# Nothing is signed or stored (no sessions, no users), so a per-process key is enough.
SECRET_KEY = os.environ.get("SECRET_KEY") or get_random_secret_key()

ALLOWED_HOSTS = _list("ALLOWED_HOSTS", "localhost,127.0.0.1")
if os.environ.get("VERCEL"):
    # Every deployment gets its own subdomain. No response is built from the host name.
    ALLOWED_HOSTS.append(".vercel.app")
CORS_ALLOWED_ORIGINS = _list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
CORS_EXPOSE_HEADERS = ["X-Request-Id"]

INSTALLED_APPS = ["corsheaders", "rest_framework", "drf_spectacular"]
MIDDLEWARE = [
    "trips.http.middleware.RequestIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
APPEND_SLASH = False
DATABASES: dict[str, dict[str, str]] = {}
USE_TZ = True
TIME_ZONE = "UTC"
DATA_UPLOAD_MAX_MEMORY_SIZE = 10_000

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# Vercel already redirects to HTTPS before a request gets here.
SECURE_SSL_REDIRECT = (
    not DEBUG
    and not os.environ.get("VERCEL")
    and os.environ.get("SSL_REDIRECT", "true").lower() == "true"
)
SECURE_REDIRECT_EXEMPT = [r"^api/health$"]
SECURE_HSTS_SECONDS = 0 if DEBUG else 31_536_000

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 6000},
    }
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "trips.http.errors.problem_details",
    "DEFAULT_THROTTLE_RATES": {"plan": "20/min", "places": "120/min"},
    "NUM_PROXIES": int(os.environ.get("NUM_PROXIES", "1")),
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Weather-Aware Truck Routing API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "trips.http.middleware.RequestIdFilter"}},
    "formatters": {
        "line": {"format": "{levelname} {name} request={request_id} {message}", "style": "{"}
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["request_id"],
            "formatter": "line",
        }
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    # httpx logs full URLs at INFO, and TomTom's key travels in the URL.
    "loggers": {"httpx": {"level": "WARNING"}, "httpcore": {"level": "WARNING"}},
}
