#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON_BIN="${PYTHON_BIN:-$ROOT/.venv/bin/python}"
if [[ ! -x "$PYTHON_BIN" ]]; then PYTHON_BIN=python; fi

echo "[1/5] Frontend typecheck and production build"
npm --prefix frontend run build

echo "[2/5] Migration consistency"
"$PYTHON_BIN" manage.py makemigrations --check --dry-run

echo "[3/5] Django system checks"
"$PYTHON_BIN" manage.py check

echo "[4/5] Isolated storefront integration tests"
"$PYTHON_BIN" manage.py test apps.storefront --settings=config.settings.test --noinput

echo "[5/5] Python bytecode compilation"
"$PYTHON_BIN" -m compileall -q apps config manage.py

echo "All local verification checks passed."
