from .base import *  # noqa: F403,F401

# Optional standalone Vite access; the primary entry is Django on port 8000.
CSRF_TRUSTED_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

CSRF_COOKIE_SECURE = False
SESSION_COOKIE_SECURE = False
