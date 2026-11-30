#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
if [[ "${CHOKHER_ALO_MIGRATE_DATABASE:-}" == "1" && "${VERCEL_ENV:-}" != "production" ]]; then
  echo "Database migration requires an explicitly requested production deployment." >&2
  exit 1
fi
npm --prefix frontend ci --include=dev
npm --prefix frontend run build
if [[ "${CHOKHER_ALO_MIGRATE_DATABASE:-}" == "1" ]]; then
  python manage.py migrate --plan
  python manage.py migrate --noinput
fi
# Vercel's Django integration collects STATICFILES_DIRS after this build.
# Keep the manifest in frontend/dist for Django's document renderer.
