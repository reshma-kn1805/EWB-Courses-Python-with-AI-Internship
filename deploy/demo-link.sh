#!/usr/bin/env bash
set -euo pipefail

# Starts an isolated, READ-ONLY demo instance of CR Desk on 127.0.0.1:8001
# (using its own fictional demo_crdesk.db, NEVER crdesk.db) and exposes ONLY
# port 8001 through a temporary Cloudflare Quick Tunnel for judges.
#
# The normal private CR Desk instance (crdesk.service on 127.0.0.1:8000) is
# NEVER tunneled or touched by this script.
#
# Stopping this script (Ctrl+C, SIGINT, SIGTERM) cleanly stops BOTH the demo
# uvicorn server on port 8001 and the cloudflared tunnel process.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
DEMO_HOST="127.0.0.1"
DEMO_PORT="8001"
TARGET_URL="http://${DEMO_HOST}:${DEMO_PORT}"
DEMO_DB_PATH="${DEMO_DB_PATH:-${APP_DIR}/demo_crdesk.db}"

# Hard safety guard: refuse to ever tunnel port 8000 or touch crdesk.db.
if [[ "${DEMO_PORT}" == "8000" ]]; then
  echo "Refusing to tunnel port 8000. Demo mode must run on port 8001 only." >&2
  exit 1
fi
if [[ "$(basename "${DEMO_DB_PATH}")" == "crdesk.db" ]]; then
  echo "Refusing to use crdesk.db for demo mode. Use a separate fictional database file." >&2
  exit 1
fi

if [[ ! -x "${APP_DIR}/venv/bin/uvicorn" ]]; then
  echo "Missing ${APP_DIR}/venv/bin/uvicorn. Create the venv and install requirements first." >&2
  exit 1
fi

if ! command -v cloudflared >/dev/null 2>&1; then
  echo "Error: cloudflared is not installed." >&2
  exit 1
fi

UVICORN_PID=""
TUNNEL_PID=""
TAIL_PID=""
TMP_DIR="$(mktemp -d)"
TUNNEL_LOG="${TMP_DIR}/cloudflared.log"
touch "${TUNNEL_LOG}"

cleanup() {
  local rc=$?
  echo ""
  echo "Stopping demo tunnel and demo server..."
  if [[ -n "${TAIL_PID}" ]] && kill -0 "${TAIL_PID}" 2>/dev/null; then
    kill "${TAIL_PID}" 2>/dev/null || true
    wait "${TAIL_PID}" 2>/dev/null || true
  fi
  if [[ -n "${TUNNEL_PID}" ]] && kill -0 "${TUNNEL_PID}" 2>/dev/null; then
    kill "${TUNNEL_PID}" 2>/dev/null || true
    wait "${TUNNEL_PID}" 2>/dev/null || true
  fi
  if [[ -n "${UVICORN_PID}" ]] && kill -0 "${UVICORN_PID}" 2>/dev/null; then
    kill "${UVICORN_PID}" 2>/dev/null || true
    wait "${UVICORN_PID}" 2>/dev/null || true
  fi
  rm -rf "${TMP_DIR}"
  echo "Demo stopped."
  exit "${rc}"
}
trap cleanup EXIT INT TERM

cd "${APP_DIR}"

echo "Seeding isolated fictional demo database: ${DEMO_DB_PATH}"
DATABASE_URL="sqlite:///${DEMO_DB_PATH}" DEMO_MODE=true \
  "${APP_DIR}/venv/bin/python" -m app.demo_seed

echo "Starting read-only CR Desk demo server on ${TARGET_URL}..."
DATABASE_URL="sqlite:///${DEMO_DB_PATH}" \
DEMO_MODE=true \
DEMO_MAX_QUESTION_LENGTH="${DEMO_MAX_QUESTION_LENGTH:-300}" \
DEMO_RATE_LIMIT_REQUESTS="${DEMO_RATE_LIMIT_REQUESTS:-10}" \
DEMO_RATE_LIMIT_WINDOW_SECONDS="${DEMO_RATE_LIMIT_WINDOW_SECONDS:-60}" \
  "${APP_DIR}/venv/bin/uvicorn" app.main:app --host "${DEMO_HOST}" --port "${DEMO_PORT}" &
UVICORN_PID=$!

# Wait until port 8001 responds and confirms demo_mode=true.
READY=0
for _ in $(seq 1 30); do
  if ! kill -0 "${UVICORN_PID}" 2>/dev/null; then
    echo "Error: demo uvicorn exited unexpectedly." >&2
    exit 1
  fi
  HEALTH_JSON="$(curl -fsS --max-time 2 "${TARGET_URL}/health" 2>/dev/null || true)"
  if [[ -n "${HEALTH_JSON}" ]] && echo "${HEALTH_JSON}" | grep -q '"demo_mode":true'; then
    READY=1
    break
  fi
  sleep 1
done

if [[ "${READY}" -ne 1 ]]; then
  echo "Error: demo server on ${TARGET_URL} failed readiness check." >&2
  exit 1
fi

echo "Demo server ready (demo_mode=true, port=${DEMO_PORT})."
echo "Starting Cloudflare Quick Tunnel to ${TARGET_URL} (read-only demo, no OTP)..."

GODEBUG=netdns=cgo cloudflared tunnel --no-autoupdate --edge-ip-version 4 --url "${TARGET_URL}" >"${TUNNEL_LOG}" 2>&1 &
TUNNEL_PID=$!

# Print tunnel logs live and highlight the generated trycloudflare URL.
URL_PRINTED=0
tail -f "${TUNNEL_LOG}" | while IFS= read -r line; do
  echo "${line}"
  if [[ "${URL_PRINTED}" -eq 0 ]] && [[ "${line}" =~ (https://[a-zA-Z0-9-]+\.trycloudflare\.com) ]] && [[ "${BASH_REMATCH[1]}" != "https://api.trycloudflare.com" ]]; then
    echo ""
    echo "================================================================"
    echo "READ-ONLY DEMO URL: ${BASH_REMATCH[1]}"
    echo "Target: ${TARGET_URL} (port 8000 stays private)"
    echo "Press Ctrl+C to stop both the tunnel and demo server."
    echo "================================================================"
    echo ""
    URL_PRINTED=1
  fi
done &
TAIL_PID=$!

# Keep running until cloudflared or uvicorn exits.
while kill -0 "${TUNNEL_PID}" 2>/dev/null && kill -0 "${UVICORN_PID}" 2>/dev/null; do
  sleep 1
done
