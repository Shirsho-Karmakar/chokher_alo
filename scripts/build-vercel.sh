#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
npm --prefix frontend ci --include=dev
npm --prefix frontend run build
# Vercel's Django integration collects STATICFILES_DIRS after this build.
# Keep the manifest in frontend/dist for Django's document renderer.
