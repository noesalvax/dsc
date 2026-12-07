#!/usr/bin/env bash
# Levanta la API (puerto 8000) y la interfaz (puerto 3000) para la demo.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-../.venv/bin/python}"

"$PY" -m proyecto.construir_indice
"$PY" -m uvicorn proyecto.api:app --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT

(cd web && [ -d node_modules ] || npm install)
(cd web && npm run dev)
