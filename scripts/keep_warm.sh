#!/usr/bin/env bash
# Ping NEXUS backend /health so Render Free stays awake.
# Render Free sleeps after ~15 minutes idle; a cold start can take ~1 minute.
# Keeping the service warm uses free instance hours (~720h/month if 24/7).
# Free plan is capped at ~750h/month — do not also leave a second old service running.
#
# Usage:
#   NEXUS_BACKEND_URL=https://your-service.onrender.com ./scripts/keep_warm.sh
#   ./scripts/keep_warm.sh https://your-service.onrender.com
# Cron example (every 10 minutes):
#   */10 * * * * NEXUS_BACKEND_URL=https://your-service.onrender.com /path/to/repo/scripts/keep_warm.sh >>/tmp/nexus-keep-warm.log 2>&1

set -euo pipefail

BASE="${1:-${NEXUS_BACKEND_URL:-}}"
if [[ -z "${BASE}" ]]; then
  echo "keep_warm: set NEXUS_BACKEND_URL or pass the HTTPS base URL as argv[1]" >&2
  exit 2
fi

# Strip trailing slash; allow either base or full /health URL.
BASE="${BASE%/}"
if [[ "${BASE}" == */health ]]; then
  HEALTH_URL="${BASE}"
else
  HEALTH_URL="${BASE}/health"
fi

if [[ "${HEALTH_URL}" != https://* ]]; then
  echo "keep_warm: refusing non-HTTPS URL (got ${HEALTH_URL})" >&2
  exit 2
fi

# One quick attempt; exit non-zero on failure so cron/CI can alert.
HTTP_CODE="$(curl -fsS -o /tmp/nexus-keep-warm-body.$$ -w '%{http_code}' \
  --connect-timeout 15 --max-time 45 \
  -H 'Accept: application/json' \
  "${HEALTH_URL}" || true)"

BODY="$(cat /tmp/nexus-keep-warm-body.$$ 2>/dev/null || true)"
rm -f /tmp/nexus-keep-warm-body.$$

if [[ "${HTTP_CODE}" != "200" ]]; then
  echo "keep_warm: ${HEALTH_URL} -> HTTP ${HTTP_CODE:-000}" >&2
  echo "${BODY}" >&2
  exit 1
fi

echo "keep_warm: ok ${HEALTH_URL} (${BODY})"
