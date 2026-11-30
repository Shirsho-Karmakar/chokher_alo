import os
from pathlib import Path

import environ


BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
)

environ.Env.read_env(BASE_DIR / ".env")


SECRET_KEY = env("DJANGO_SECRET_KEY")

DEBUG = env.bool("DJANGO_DEBUG")

ALLOWED_HOSTS = env.list(
    "DJANGO_ALLOWED_HOSTS",
    default=["localhost", "127.0.0.1"],
)


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "apps.accounts.apps.AccountsConfig",
    "apps.wholesale.apps.WholesaleConfig",
    "apps.locations.apps.LocationsConfig",
    "apps.catalog.apps.CatalogConfig",
    "apps.prescriptions.apps.PrescriptionsConfig",
    "apps.lenses.apps.LensesConfig",
    "apps.wholesale_catalog.apps.WholesaleCatalogConfig",
    "apps.wholesale_cart.apps.WholesaleCartConfig",
    "apps.wholesale_orders.apps.WholesaleOrdersConfig",
    "apps.retail_cart.apps.RetailCartConfig",
    "apps.retail_orders.apps.RetailOrdersConfig",
    "apps.storefront.apps.StorefrontConfig",
    "apps.dashboard.apps.DashboardConfig",
]


MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.accounts.session_middleware.IndependentSessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "apps.accounts.session_middleware.IndependentCsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.session_middleware.ApiAuthenticationMiddleware",
    "apps.accounts.middleware.AccountModeIsolationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


ROOT_URLCONF = "config.urls"


TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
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
ASGI_APPLICATION = "config.asgi.application"


DATABASE_URL = env("DATABASE_URL", default="").strip()
if DATABASE_URL:
    # Hosting integrations supply a single URL. Resolve it before production
    # settings import this module, without requiring unrelated local DB fields.
    DATABASES = {"default": env.db_url_config(DATABASE_URL)}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("DB_NAME"),
            "USER": env("DB_USER"),
            "PASSWORD": env("DB_PASSWORD"),
            "HOST": env("DB_HOST", default="127.0.0.1"),
            "PORT": env("DB_PORT", default="5432"),
            "CONN_MAX_AGE": 60,
        }
    }


AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "UserAttributeSimilarityValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "MinimumLengthValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "CommonPasswordValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "NumericPasswordValidator"
        ),
    },
]


AUTH_USER_MODEL = "accounts.User"


LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"

USE_I18N = True
USE_TZ = True


STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [
    ("products", BASE_DIR / "frontend" / "public" / "products"),
]
if (BASE_DIR / "frontend" / "dist").is_dir():
    STATICFILES_DIRS.append(("storefront", BASE_DIR / "frontend" / "dist"))

STOREFRONT_VITE_DEV_SERVER = env("STOREFRONT_VITE_DEV_SERVER", default="").rstrip("/")
STOREFRONT_DEMO_CATALOG = env.bool("STOREFRONT_DEMO_CATALOG", default=False)
STOREFRONT_MANIFEST = BASE_DIR / "frontend" / "dist" / ".vite" / "manifest.json"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"


DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


WHOLESALE_LOGIN_URL = "/wholesale/login/"

# Distinct cookies intentionally retire the old shared `sessionid` login.
# Both cookies use / so staff APIs can use the admin identity independently.
SESSION_COOKIE_NAME = "chokher_alo_customer_session"
ADMIN_SESSION_COOKIE_NAME = "chokher_alo_admin_session"
ADMIN_CSRF_COOKIE_NAME = "chokher_alo_admin_csrf"
SESSION_COOKIE_AGE = env.int("DJANGO_SESSION_COOKIE_AGE", default=14 * 24 * 60 * 60)
ADMIN_SESSION_COOKIE_AGE = env.int("DJANGO_ADMIN_SESSION_COOKIE_AGE", default=14 * 24 * 60 * 60)
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_SAVE_EVERY_REQUEST = True

# Phone OTP authentication
PHONE_EMAIL_CLIENT_ID = env("PHONE_EMAIL_CLIENT_ID", default="").strip()
PHONE_EMAIL_TIMEOUT_SECONDS = env.int("PHONE_EMAIL_TIMEOUT_SECONDS", default=10)
PHONE_EMAIL_LOGIN_TTL_SECONDS = 600
PHONE_OTP_PROVIDER = env(
    "PHONE_OTP_PROVIDER",
    default=(
        "apps.accounts.otp.providers.console."
        "ConsoleOTPProvider"
    ),
)
PHONE_OTP_CODE_LENGTH = env.int(
    "PHONE_OTP_CODE_LENGTH",
    default=6,
)
PHONE_OTP_TTL_SECONDS = env.int(
    "PHONE_OTP_TTL_SECONDS",
    default=300,
)
PHONE_OTP_RESEND_SECONDS = env.int(
    "PHONE_OTP_RESEND_SECONDS",
    default=60,
)
PHONE_OTP_MAX_ATTEMPTS = env.int(
    "PHONE_OTP_MAX_ATTEMPTS",
    default=5,
)
PHONE_OTP_MAX_SENDS_PER_HOUR = env.int(
    "PHONE_OTP_MAX_SENDS_PER_HOUR",
    default=5,
)



# Razorpay payment gateway
RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "")
RAZORPAY_WEBHOOK_SECRET = os.environ.get(
    "RAZORPAY_WEBHOOK_SECRET",
    "",
)
RAZORPAY_API_BASE_URL = os.environ.get(
    "RAZORPAY_API_BASE_URL",
    "https://api.razorpay.com/v1",
)
RAZORPAY_REQUEST_TIMEOUT_SECONDS = int(
    os.environ.get("RAZORPAY_REQUEST_TIMEOUT_SECONDS", "15")
)


# Retail notification delivery
DEFAULT_FROM_EMAIL = os.environ.get(
    "DEFAULT_FROM_EMAIL",
    "Chokher Alo <no-reply@localhost>",
)

EMAIL_BACKEND = os.environ.get(
    "DJANGO_EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend",
)

RETAIL_NOTIFICATION_EMAIL_BACKEND = os.environ.get(
    "RETAIL_NOTIFICATION_EMAIL_BACKEND",
    (
        "apps.retail_orders.notifications."
        "DjangoEmailNotificationBackend"
    ),
)

RETAIL_NOTIFICATION_SMS_BACKEND = os.environ.get(
    "RETAIL_NOTIFICATION_SMS_BACKEND",
    (
        "apps.retail_orders.notifications."
        "DevelopmentSMSNotificationBackend"
    ),
)

RETAIL_NOTIFICATION_MAX_ATTEMPTS = int(
    os.environ.get(
        "RETAIL_NOTIFICATION_MAX_ATTEMPTS",
        "5",
    )
)

RETAIL_NOTIFICATION_BATCH_SIZE = int(
    os.environ.get(
        "RETAIL_NOTIFICATION_BATCH_SIZE",
        "100",
    )
)

WHOLESALE_INVOICE_SELLER_NAME = os.environ.get(
    "WHOLESALE_INVOICE_SELLER_NAME",
    "Chokher Alo",
)
WHOLESALE_INVOICE_SELLER_GSTIN = os.environ.get(
    "WHOLESALE_INVOICE_SELLER_GSTIN",
    "",
)
WHOLESALE_INVOICE_SELLER_ADDRESS = os.environ.get(
    "WHOLESALE_INVOICE_SELLER_ADDRESS",
    "",
)
WHOLESALE_INVOICE_SELLER_STATE = os.environ.get(
    "WHOLESALE_INVOICE_SELLER_STATE",
    "",
)
WHOLESALE_INVOICE_SELLER_EMAIL = os.environ.get(
    "WHOLESALE_INVOICE_SELLER_EMAIL",
    "",
)

# MSG91 OTP delivery
MSG91_AUTH_KEY = env("MSG91_AUTH_KEY", default="")
MSG91_TEMPLATE_ID = env("MSG91_TEMPLATE_ID", default="")
MSG91_OTP_ENDPOINT = env(
    "MSG91_OTP_ENDPOINT",
    default="https://control.msg91.com/api/v5/otp",
)
MSG91_TIMEOUT_SECONDS = env.int(
    "MSG91_TIMEOUT_SECONDS",
    default=10,
)

# Optional Meta WhatsApp authentication-template delivery. Keep secrets server-side.
WHATSAPP_ACCESS_TOKEN = env("WHATSAPP_ACCESS_TOKEN", default="")
WHATSAPP_PHONE_NUMBER_ID = env("WHATSAPP_PHONE_NUMBER_ID", default="")
WHATSAPP_API_VERSION = env("WHATSAPP_API_VERSION", default="v27.0")
WHATSAPP_OTP_TEMPLATE_NAME = env("WHATSAPP_OTP_TEMPLATE_NAME", default="")
WHATSAPP_TEMPLATE_LANGUAGE = env("WHATSAPP_TEMPLATE_LANGUAGE", default="en_US")
WHATSAPP_TIMEOUT_SECONDS = env.int("WHATSAPP_TIMEOUT_SECONDS", default=10)

