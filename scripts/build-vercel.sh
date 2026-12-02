#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
if [[ "${CHOKHER_ALO_MIGRATE_DATABASE:-}" == "1" && "${VERCEL_ENV:-}" != "production" ]]; then
  echo "Database migration requires an explicitly requested production deployment." >&2
  exit 1
fi
if [[ "${CHOKHER_ALO_EXAMPLE_LENSES:-}" == "1" && "${VERCEL_ENV:-}" != "production" ]]; then
  echo "Example lens setup requires an explicitly requested production deployment." >&2
  exit 1
fi
if [[ -n "${CHOKHER_ALO_RECONCILE_PAYMENTS:-}" && "${VERCEL_ENV:-}" != "production" ]]; then
  echo "Payment reconciliation requires an explicitly requested production deployment." >&2
  exit 1
fi
# Import the deployed storage API during the build, rather than discovering an
# incompatible SDK only when a customer requests an image or uploads a file.
python -c 'from vercel.blob import BlobClient; from config.storage import VercelPrivateBlobStorage'
npm --prefix frontend ci --include=dev
npm --prefix frontend run build
if [[ "${CHOKHER_ALO_MIGRATE_DATABASE:-}" == "1" ]]; then
  python manage.py migrate --plan
  python manage.py migrate --noinput
fi
if [[ "${CHOKHER_ALO_EXAMPLE_LENSES:-}" == "1" ]]; then
  python manage.py configure_example_lenses
  python manage.py configure_example_lenses --apply --enable-frames
fi
if [[ "${CHOKHER_ALO_RECONCILE_PAYMENTS:-}" == "1" ]]; then
  python manage.py reconcile_retail_payments --apply
elif [[ "${CHOKHER_ALO_RECONCILE_PAYMENTS:-}" == "all" ]]; then
  python manage.py reconcile_retail_payments --all-awaiting --apply
fi
# Vercel's Django integration collects STATICFILES_DIRS after this build.
# Keep the manifest in frontend/dist for Django's document renderer.

# Explicit operator-only fixture for authenticated hosted verification. Ordinary
# Git builds do not create test accounts or credentials.
if [[ -n "${CHOKHER_ALO_CART_SMOKE_NONCE:-}" ]]; then
  python scripts/create-cart-smoke-fixture.py
fi
