"""Isolated test settings. Never connect to the application's configured DB."""
import os
import tempfile

from .base import *  # noqa: F403,F401

DATABASES = {
    "default": env.db_url_config(  # noqa: F405
        os.environ.get("TEST_DATABASE_URL", "sqlite:///:memory:")
    )
}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
MEDIA_ROOT = tempfile.mkdtemp(prefix="chokher-alo-tests-")
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
STOREFRONT_VITE_DEV_SERVER = ""
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]
PHONE_EMAIL_CLIENT_ID = ""
