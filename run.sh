#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

if [[ ! -d .venv ]]; then
  python -m venv .venv
fi
source .venv/bin/activate
python -m pip install -r requirements.txt

if [[ "${MEDISCRIBE_INSTALL_MODELS:-0}" == "1" ]]; then
  python -m pip install -r requirements-models.txt
fi

if [[ "${MEDISCRIBE_START_FRONTEND:-1}" == "1" ]]; then
  (cd "$ROOT_DIR" && npm install && npm run dev -- --host 127.0.0.1) &
fi
exec uvicorn app.main:app --host 127.0.0.1 --port "${MEDISCRIBE_PORT:-8000}"
