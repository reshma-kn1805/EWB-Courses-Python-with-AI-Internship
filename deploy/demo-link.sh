#!/usr/bin/env bash
set -euo pipefail

# Starts a temporary, email-protected Cloudflare Quick Tunnel to CR Desk
# on http://127.0.0.1:8000. Refuses to run without at least one --allowed-mail.
#
# Usage:
#   bash deploy/demo-link.sh you@example.com
#   bash deploy/demo-link.sh you@example.com reviewer@example.com
#   bash deploy/demo-link.sh "you@example.com,reviewer@example.com"

TARGET_URL="http://127.0.0.1:8000"

if [[ "$#" -lt 1 ]]; then
  echo "Error: at least one allowed email address is required." >&2
  echo "Usage: bash deploy/demo-link.sh email1@example.com [email2@example.com ...]" >&2
  exit 1
fi

if ! command -v cloudflared >/dev/null 2>&1; then
  echo "Error: cloudflared is not installed." >&2
  exit 1
fi

if ! cloudflared tunnel --help 2>&1 | grep -q -- '--allowed-mail'; then
  echo "Error: installed cloudflared does not support --allowed-mail (need >= 2026.9.3)." >&2
  exit 1
fi

EMAIL_REGEX='^(\*|[A-Za-z0-9._%+-]+)@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$'
ALLOWED_ARGS=()
for raw_arg in "$@"; do
  IFS=',' read -r -a parts <<< "${raw_arg}"
  for part in "${parts[@]}"; do
    email="$(echo "${part}" | xargs)"
    if [[ -z "${email}" ]]; then
      continue
    fi
    if [[ ! "${email}" =~ ${EMAIL_REGEX} ]]; then
      echo "Error: invalid email or wildcard domain pattern: '${email}'" >&2
      exit 1
    fi
    ALLOWED_ARGS+=(--allowed-mail "${email}")
  done
done

if [[ "${#ALLOWED_ARGS[@]}" -lt 2 ]]; then
  echo "Error: no valid allowed email addresses provided." >&2
  exit 1
fi

if ! curl -fsS --max-time 3 "${TARGET_URL}/health" >/dev/null 2>&1; then
  echo "Warning: ${TARGET_URL}/health is not responding yet. Ensure crdesk.service is running." >&2
fi

echo "Starting email-protected Cloudflare Quick Tunnel to ${TARGET_URL}..."
echo "Press Ctrl+C to stop the demo tunnel."

URL_PRINTED=0
exec cloudflared tunnel --no-autoupdate --url "${TARGET_URL}" "${ALLOWED_ARGS[@]}" 2>&1 | while IFS= read -r line; do
  echo "${line}"
  if [[ "${URL_PRINTED}" -eq 0 ]] && [[ "${line}" =~ (https://[a-zA-Z0-9-]+\.trycloudflare\.com) ]]; then
    echo ""
    echo "================================================================"
    echo "LIVE DEMO URL (email-protected): ${BASH_REMATCH[1]}"
    echo "================================================================"
    echo ""
    URL_PRINTED=1
  fi
done
