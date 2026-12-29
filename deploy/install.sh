#!/usr/bin/env bash
set -euo pipefail

# Installs, enables, and starts CR Desk as a non-root systemd service.
# Run as your normal user with sudo access:  bash deploy/install.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
APP_USER="${CRDESK_USER:-$(id -un)}"
APP_GROUP="${CRDESK_GROUP:-$(id -gn)}"
UNIT_TEMPLATE="${SCRIPT_DIR}/crdesk.service"
UNIT_DEST="/etc/systemd/system/crdesk.service"

if [[ "${APP_USER}" == "root" ]]; then
  echo "Refusing to install crdesk.service as root. Set CRDESK_USER or run as a non-root user." >&2
  exit 1
fi

if [[ ! -x "${APP_DIR}/venv/bin/uvicorn" ]]; then
  echo "Missing ${APP_DIR}/venv/bin/uvicorn. Create the venv and install requirements first." >&2
  exit 1
fi

if [[ ! -f "${APP_DIR}/.env" ]]; then
  cp "${APP_DIR}/.env.example" "${APP_DIR}/.env"
  echo "Created ${APP_DIR}/.env from .env.example"
fi

# Verify RAM note for model selection (informational only; does not modify .env).
TOTAL_RAM_KB="$(awk '/MemTotal:/ {print $2}' /proc/meminfo)"
if [[ -n "${TOTAL_RAM_KB}" ]] && (( TOTAL_RAM_KB < 8388608 )); then
  echo "Note: detected RAM is under 8 GiB (${TOTAL_RAM_KB} KiB). If llama3.2:3b feels slow, set OLLAMA_MODEL=llama3.2:1b in .env."
fi

TMP_UNIT="$(mktemp)"
trap 'rm -f "${TMP_UNIT}"' EXIT

sed \
  -e "s|__APP_USER__|${APP_USER}|g" \
  -e "s|__APP_GROUP__|${APP_GROUP}|g" \
  -e "s|__APP_DIR__|${APP_DIR}|g" \
  "${UNIT_TEMPLATE}" > "${TMP_UNIT}"

echo "Installing systemd unit to ${UNIT_DEST} (User=${APP_USER}, WorkingDirectory=${APP_DIR})"
sudo install -m 0644 "${TMP_UNIT}" "${UNIT_DEST}"
sudo systemctl daemon-reload
sudo systemctl enable --now crdesk.service

echo "Service installed and started. Check status with:"
echo "  sudo systemctl status crdesk.service"
echo "  sudo journalctl -u crdesk.service -n 50 --no-pager"
