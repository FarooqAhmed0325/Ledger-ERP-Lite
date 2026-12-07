"""Render-only settings for the disposable, read-only public demonstration."""
import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

DEBUG = False

if env("DB_ENGINE", "sqlite").lower() != "sqlite":
    raise ImproperlyConfigured("The public demo must use its disposable SQLite database.")

if len(SECRET_KEY) < 50 or any(  # noqa: F405
    marker in SECRET_KEY.upper() for marker in ("CHANGE", "REPLACE", "EXAMPLE")  # noqa: F405
):
    raise ImproperlyConfigured("Render must provide a generated SECRET_KEY of at least 50 characters.")

DEMO_LOGIN_EMAIL = env("DEMO_LOGIN_EMAIL", "demo@ledger-erp.invalid").strip().lower()
DEMO_LOGIN_PASSWORD = env("DEMO_LOGIN_PASSWORD")
if len(DEMO_LOGIN_PASSWORD) < 16:
    raise ImproperlyConfigured("DEMO_LOGIN_PASSWORD must be at least 16 characters.")

INTERNAL_PROXY_TOKEN = env("INTERNAL_PROXY_TOKEN")  # noqa: F405
if len(INTERNAL_PROXY_TOKEN) < 32:
    raise ImproperlyConfigured("Render must provide a generated INTERNAL_PROXY_TOKEN of at least 32 characters.")
if not boolean("TRUST_PROXY", False):  # noqa: F405
    raise ImproperlyConfigured("TRUST_PROXY must be true because Render terminates HTTPS before Next.js.")

render_hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip().lower()
extra_hosts = [item.strip() for item in os.getenv("DEMO_EXTRA_HOSTS", "").split(",") if item.strip()]
extra_origins = [item.strip() for item in os.getenv("DEMO_EXTRA_ORIGINS", "").split(",") if item.strip()]
ALLOWED_HOSTS = sorted(set(["127.0.0.1", "localhost", *extra_hosts, *([render_hostname] if render_hostname else [])]))  # noqa: F405
CSRF_TRUSTED_ORIGINS = sorted(set([*extra_origins, *([f"https://{render_hostname}"] if render_hostname else [])]))  # noqa: F405
BASE_URL = env("BASE_URL", f"https://{render_hostname}" if render_hostname else "https://localhost")  # noqa: F405

# Render terminates TLS at its edge. The private Next.js-to-Django hop carries
# a generated token; TrustedProxyMiddleware removes unverified forwarding data.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SAMESITE = "Lax"
SECURE_HSTS_SECONDS = 0
SECURE_CONTENT_TYPE_NOSNIFF = True
REQUIRE_PRIVILEGED_MFA = False
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Public demo visitors use the auditor role, and a second guard blocks all
# account/data mutations even if a future view accidentally omits a permission check.
MIDDLEWARE = list(MIDDLEWARE)  # noqa: F405
_auth_middleware = "django.contrib.auth.middleware.AuthenticationMiddleware"
MIDDLEWARE.insert(
    MIDDLEWARE.index(_auth_middleware) + 1,
    "erp.demo_middleware.PublicDemoReadOnlyMiddleware",
)
