#!/usr/bin/env bash
# Run a command against a disposable Profilarr container, with PROFILARR_URL
# (without /api/v1), PROFILARR_API_KEY and PROFILARR_VERSION exported.
#
# Usage: with-profilarr.sh <command> [args...]
set -euo pipefail

if [ "$#" -eq 0 ]; then
  echo "usage: $0 <command> [args...]" >&2
  exit 2
fi

# shellcheck source=versions.env
source "$(cd "$(dirname "$0")/.." && pwd)/versions.env"

engine="${CONTAINER_ENGINE:-}"
if [ -z "$engine" ]; then
  if command -v docker >/dev/null; then
    engine=docker
  elif command -v podman >/dev/null; then
    engine=podman
  else
    echo "with-profilarr: neither docker nor podman is available" >&2
    exit 1
  fi
fi

image="${PROFILARR_IMAGE}:${PROFILARR_VERSION}@${PROFILARR_DIGEST}"

name="profilarr-py-$$"
random_hex() { od -An -N"$1" -tx1 /dev/urandom | tr -d ' \n'; }
api_key="$(random_hex 24)"
password="$(random_hex 16)"

cleanup() {
  "$engine" rm -f "$name" >/dev/null 2>&1 || true
}
trap cleanup EXIT

# Start empty and offline: no default database, no announcements feed.
"$engine" pull -q "$image" >/dev/null
"$engine" run -d --rm --name "$name" \
  -p 127.0.0.1::6868 \
  -e "PROFILARR_API_KEY=${api_key}" \
  -e INTEGRATION_TEST=1 \
  -e PROFILARR_BULLETIN_URL=http://127.0.0.1:9 \
  "$image" >/dev/null

address="$("$engine" port "$name" 6868/tcp | head -n1)"
url="http://${address}"

status_of() {
  curl -s -o /dev/null -w '%{http_code}' "$@" || true
}

# Before first-run setup, health redirects to /auth/setup.
ready=false
for _ in $(seq 1 90); do
  if [ "$(status_of "${url}/api/v1/health")" = 303 ]; then
    ready=true
    break
  fi
  sleep 1
done

if [ "$ready" != true ]; then
  echo "with-profilarr: Profilarr did not start at ${url}" >&2
  "$engine" logs "$name" >&2 || true
  exit 1
fi

curl -sS -o /dev/null -X POST \
  -H "Origin: ${url}" \
  --data-urlencode username=profilarr-py \
  --data-urlencode "password=${password}" \
  --data-urlencode "confirmPassword=${password}" \
  "${url}/auth/setup"

if [ "$(status_of "${url}/api/v1/health")" != 200 ] \
  || [ "$(status_of "${url}/api/v1/status")" != 401 ] \
  || [ "$(status_of -H "X-Api-Key: ${api_key}" "${url}/api/v1/status")" != 200 ]; then
  echo "with-profilarr: first-run setup did not complete at ${url}" >&2
  "$engine" logs "$name" >&2 || true
  exit 1
fi

export PROFILARR_URL="$url" PROFILARR_API_KEY="$api_key" PROFILARR_VERSION
"$@"
