#!/usr/bin/env bash
set -euo pipefail
PHASE="$(cat ari/PHASE)"
echo "phase=$PHASE"
if [ "$PHASE" = "2" ]; then
  rm -rf /tmp/ari && cp -r ari /tmp/ari
  exec bash /tmp/ari/run2.sh
fi
