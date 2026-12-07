from .base import *

if boolean("DEBUG"):
    raise ImproperlyConfigured("DEBUG must be false in production.")
if len(SECRET_KEY) < 50 or any(marker in SECRET_KEY.upper() for marker in ("CHANGE", "REPLACE", "EXAMPLE")):
    raise ImproperlyConfigured("Production requires a unique SECRET_KEY of at least 50 characters.")
if not MFA_ENCRYPTION_KEY:
    raise ImproperlyConfigured("Set MFA_ENCRYPTION_KEY before production startup.")
try:
    from cryptography.fernet import Fernet
    Fernet(MFA_ENCRYPTION_KEY.encode())
except Exception as exc:
    raise ImproperlyConfigured("MFA_ENCRYPTION_KEY must be a valid Fernet key.") from exc
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS or "testserver" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("Set explicit production ALLOWED_HOSTS.")
if not BASE_URL.startswith("https://"):
    raise ImproperlyConfigured("Production BASE_URL must use HTTPS.")
if DATABASES["default"]["ENGINE"] != "django.db.backends.mysql":
    raise ImproperlyConfigured("Production requires MySQL 8+ or MariaDB 10.11+. SQLite is local-test only.")
if DATABASES["default"]["USER"].lower() == "root" or not DATABASES["default"]["PASSWORD"]:
    raise ImproperlyConfigured("Production requires a password-protected, non-root database account.")
DEBUG = False
REQUIRE_PRIVILEGED_MFA = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
# Enable only behind the documented Nginx configuration, which overwrites this header.
if boolean("TRUST_PROXY"):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

if boolean("TRUST_PROXY") and len(INTERNAL_PROXY_TOKEN) < 32:
    raise ImproperlyConfigured("TRUST_PROXY requires a random INTERNAL_PROXY_TOKEN of at least 32 characters.")
