"""Local sample-data preview with the configured Razorpay TEST account."""
from pathlib import Path
import tempfile

from django.core.exceptions import ImproperlyConfigured

from .smoke import *  # noqa: F403,F401
from . import base as _configured

PHONE_EMAIL_CLIENT_ID = _configured.PHONE_EMAIL_CLIENT_ID

# Manual checks must not share carts/orders with the automated browser suite.
DATABASES = {"default": {**DATABASES["default"], "NAME": str(Path(tempfile.gettempdir()) / "chokher-alo-local-preview.sqlite3")}}  # noqa: F405
MEDIA_ROOT = Path(tempfile.gettempdir()) / "chokher-alo-local-preview-media"

RAZORPAY_KEY_ID = _configured.RAZORPAY_KEY_ID.strip()
RAZORPAY_KEY_SECRET = _configured.RAZORPAY_KEY_SECRET.strip()
if not RAZORPAY_KEY_ID.startswith("rzp_test_") or not RAZORPAY_KEY_SECRET:
    raise ImproperlyConfigured(
        "The local payment preview requires your Razorpay test key ID and key secret in .env. "
        "Use config.settings.smoke for a preview with online payments disabled."
    )
RAZORPAY_WEBHOOK_SECRET = _configured.RAZORPAY_WEBHOOK_SECRET.strip()
RAZORPAY_API_BASE_URL = "https://api.razorpay.com/v1"
