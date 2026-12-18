import os
from pathlib import Path

import dj_database_url
from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured

# Load only the local encryption setting from an ignored .env file when present.
# Render continues to use its Environment variables; no secrets are bundled in this ZIP.
_local_env = Path(__file__).resolve().parent.parent / ".env"
if _local_env.is_file():
    for _line in _local_env.read_text().splitlines():
        if _line.strip().startswith("ENCRYPTION_KEY="):
            os.environ.setdefault("ENCRYPTION_KEY", _line.split("=", 1)[1].strip().strip('"').strip("'"))
            break

ENCRYPTION_KEY = os.environ.get("ENCRYPTION_KEY", "")
try:
    Fernet(ENCRYPTION_KEY)
except (ValueError, TypeError) as exc:
    raise ImproperlyConfigured("Set ENCRYPTION_KEY to the original valid Fernet key before running POCA.") from exc

BASE_DIR = Path(__file__).resolve().parent.parent
ON_RENDER = os.environ.get("RENDER") == "true"
SECRET_KEY = os.environ["SECRET_KEY"] if ON_RENDER else os.environ.get(
    "SECRET_KEY", "unsafe-local-development-only-poca-demo"
)
DEBUG = False
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]", "testserver"]
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])

INSTALLED_APPS = [
    "registry.admin_site.POCAAdminConfig", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "registry",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "registry.key_guard.EncryptionKeyMiddleware", "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware", "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware", "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "registry.account.preferences_context",
    ]},
}]
DATABASES = {"default": dj_database_url.config(
    default=None if ON_RENDER else f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
    conn_max_age=60 if ON_RENDER else 0,
    conn_health_checks=True,
)}
if ON_RENDER and not DATABASES["default"]:
    raise RuntimeError("Set DATABASE_URL to the Render PostgreSQL connection string.")
AUTH_PASSWORD_VALIDATORS = [{
    "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    "OPTIONS": {"min_length": 12},
}]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Karachi"
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if ON_RENDER else None
SESSION_COOKIE_SECURE = ON_RENDER
CSRF_COOKIE_SECURE = ON_RENDER
