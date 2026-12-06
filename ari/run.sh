#!/usr/bin/env bash
set -euo pipefail
PHASE="$(cat ari/PHASE)"
echo "phase=$PHASE"
git fetch origin '+refs/heads/*:refs/remotes/origin/*'
if [ "$PHASE" = "1" ]; then
  SHA="$(cat ari/SHA43)"
  git merge-base --is-ancestor origin/main "$SHA"
  git log --oneline -1 "$SHA"
  git push origin "$SHA:refs/heads/main"
  git ls-remote origin refs/heads/main
fi
