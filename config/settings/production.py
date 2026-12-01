from .base import *  # noqa: F403,F401


DEBUG = False

# Vercel creates a unique host for each deployment. Trust only the hosts that
# belong to this deployment plus the explicitly configured customer domains.
for variable in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
    hostname = env(variable, default="").strip()  # noqa: F405
    if hostname and "/" not in hostname and hostname not in ALLOWED_HOSTS:  # noqa: F405
        ALLOWED_HOSTS.append(hostname)  # noqa: F405

# Set these through .env when the public domain is known. Keeping the list
# explicit prevents Django from trusting arbitrary browser origins.
CSRF_TRUSTED_ORIGINS = env.list(  # noqa: F405
    "DJANGO_CSRF_TRUSTED_ORIGINS",
    default=[],
)

# Safe defaults for a HTTPS deployment behind Nginx/Caddy/another reverse proxy.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = env.bool(  # noqa: F405
    "DJANGO_SECURE_SSL_REDIRECT",
    default=True,
)
SECURE_HSTS_SECONDS = env.int(  # noqa: F405
    "DJANGO_SECURE_HSTS_SECONDS",
    default=3600,
)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool(  # noqa: F405
    "DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS",
    default=False,
)
SECURE_HSTS_PRELOAD = env.bool(  # noqa: F405
    "DJANGO_SECURE_HSTS_PRELOAD",
    default=False,
)
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# Vercel / Neon
DATABASE_URL = env("DATABASE_URL", default="")  # noqa: F405

if DATABASE_URL:
    DATABASES["default"] = env.db_url_config(DATABASE_URL)  # noqa: F405
    DATABASES["default"]["CONN_MAX_AGE"] = env.int(  # noqa: F405
        "DB_CONN_MAX_AGE",
        default=0,
    )

# Register Vercel's per-request OIDC header before private Blob operations.
MIDDLEWARE.insert(0,  # noqa: F405
    "config.vercel_oidc_middleware.VercelOidcHeaderMiddleware"
)

# Private Vercel Blob store connected to this project.
BLOB_STORE_ID = env("BLOB_STORE_ID", default="")  # noqa: F405

if BLOB_STORE_ID:
    STORAGES = {
        "default": {
            "BACKEND": "config.storage.VercelPrivateBlobStorage",
        },
        "staticfiles": {
            "BACKEND": (
                "django.contrib.staticfiles.storage.StaticFilesStorage"
            ),
        },
    }
