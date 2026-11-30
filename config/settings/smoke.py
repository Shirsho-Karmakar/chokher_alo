"""Local browser-test configuration with its own disposable SQLite database."""
from pathlib import Path
import tempfile

from .test import *  # noqa: F403,F401

DEBUG = True
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": str(Path(tempfile.gettempdir()) / "chokher-alo-browser-tests.sqlite3"),
    # Cart reads refresh pricing in a transaction. Serialize SQLite writers at
    # BEGIN so simultaneous header/cart requests don't deadlock on lock upgrades.
    "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 20},
}}
STOREFRONT_SMOKE_TESTS = True
PHONE_OTP_PROVIDER = "apps.accounts.otp.providers.console.ConsoleOTPProvider"
PHONE_OTP_RESEND_SECONDS = 0
PHONE_OTP_MAX_SENDS_PER_HOUR = 100
RAZORPAY_KEY_ID = ""
RAZORPAY_KEY_SECRET = ""
RAZORPAY_WEBHOOK_SECRET = ""
MEDIA_ROOT = Path(tempfile.gettempdir()) / "chokher-alo-browser-test-media"
