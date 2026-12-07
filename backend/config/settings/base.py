import os
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BASE_DIR.parent
load_dotenv(PROJECT_ROOT / ".env", override=False, interpolate=False)

def env(name, default=None):
    value = os.getenv(name, default)
    if value is None:
        raise ImproperlyConfigured(f"Missing {name}. Run setup_local.cmd or configure the environment.")
    return value

def boolean(name, default=False):
    return str(env(name, str(default))).lower() in ("1", "true", "yes")

SECRET_KEY = env("SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = [x.strip() for x in env("ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(",") if x.strip()]
CSRF_TRUSTED_ORIGINS = [x.strip() for x in env("CSRF_TRUSTED_ORIGINS", "").split(",") if x.strip()]
BASE_URL = env("BASE_URL", "http://localhost:3000").rstrip("/")
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
    "django.contrib.messages", "django.contrib.staticfiles", "erp",
]
MIDDLEWARE = [
    "erp.middleware.TrustedProxyMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "erp.middleware.WorkspaceMiddleware", "erp.middleware.SecurityHeadersMiddleware",
    "erp.api.ApiBoundaryMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages", "erp.context.workspace",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
db_options = {
    "charset": "utf8mb4",
    "init_command": "SET sql_mode='STRICT_TRANS_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION,ONLY_FULL_GROUP_BY'",
    "isolation_level": "read committed",
}
if env("DB_SSL_CA", ""):
    db_options["ssl"] = {"ca": env("DB_SSL_CA")}
DATABASES = {"default": {
    "ENGINE": "django.db.backends.mysql", "NAME": env("DB_NAME", "ledger_erp_lite"),
    "USER": env("DB_USER", "ledger_erp_app"), "PASSWORD": env("DB_PASSWORD", ""),
    "HOST": env("DB_HOST", "127.0.0.1"), "PORT": env("DB_PORT", "3306"),
    "OPTIONS": db_options, "CONN_MAX_AGE": 60, "CONN_HEALTH_CHECKS": True,
    "TEST": {"NAME": env("TEST_DB_NAME", "test_ledger_erp_lite"), "CHARSET": "utf8mb4"},
}}
if env("DB_ENGINE", "sqlite") == "sqlite":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3",
        "NAME": env("SQLITE_PATH", str(PROJECT_ROOT / "database" / "local.sqlite3")),
        "OPTIONS": {"timeout": 30, "transaction_mode": "IMMEDIATE"}}}
CSRF_FAILURE_VIEW = "erp.api.csrf_failure"
DATA_UPLOAD_MAX_NUMBER_FIELDS = 5000
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 4
SESSION_ENGINE = "django.contrib.sessions.backends.db"
AUTH_USER_MODEL = "erp.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
LANGUAGE_CODE = "en-gb"
TIME_ZONE = "UTC"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = []
PRIVATE_MEDIA_ROOT = Path(env("PRIVATE_MEDIA_ROOT", str(PROJECT_ROOT / "storage" / "private_uploads")))
if not PRIVATE_MEDIA_ROOT.is_absolute():
    PRIVATE_MEDIA_ROOT = PROJECT_ROOT / PRIVATE_MEDIA_ROOT
LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_SAVE_EVERY_REQUEST = False
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = boolean("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Ledger ERP <noreply@localhost>")
MFA_ENCRYPTION_KEY = env("MFA_ENCRYPTION_KEY", "")
REQUIRE_PRIVILEGED_MFA = boolean("REQUIRE_PRIVILEGED_MFA", False)
LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}

INTERNAL_PROXY_TOKEN = env("INTERNAL_PROXY_TOKEN", "")
SECURE_REDIRECT_EXEMPT = [r"^health/$", r"^ready/$"]
