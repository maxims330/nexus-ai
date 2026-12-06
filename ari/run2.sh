#!/usr/bin/env bash
# Phase 2: integrate Nexus Noir into PR #44 branch on top of current main (real merge commit).
set -euo pipefail
A=/tmp/ari
BR=cursor/personalization-1576
git fetch origin '+refs/heads/*:refs/remotes/origin/*'
git checkout -q -B work "origin/$BR"
git merge -s ours --no-commit origin/main
git read-tree --reset -u origin/main
# text payload (workflow file is pushed separately: GITHUB_TOKEN cannot modify workflows)
(cd "$A/payload" && find . -type f ! -path './.github/*') | while read -r f; do
  mkdir -p "$(dirname "$f")"
  cp "$A/payload/$f" "$f"
done
# binary assets + brand script come from the #44 branch
git checkout "origin/$BR" -- phone/assets/fonts phone/assets/icon.png phone/assets/nexus_icon.png phone/assets/nexus_presplash.png scripts/render_nexus_brand.py
python3 scripts/sync_phone_zip.py --write
cp "$A/payload/.github/workflows/build-apk.yml" .github/workflows/build-apk.yml   # for the tests only
sha256sum -c "$A/manifest.txt"
python3 scripts/sync_phone_zip.py --check
python3 -m pip install -q -r requirements-dev.txt
python3 -m unittest discover -s tests 2>&1 | tail -5
git checkout origin/main -- .github/workflows/build-apk.yml   # pushed separately
git add -A
git -c user.name="Ari (Grok Bot)" -c user.email="ari-bot@users.noreply.github.com" commit -q -m "Merge main (#43) into Nexus Noir: default theme, accents, preview cards, Inter/JetBrains Mono, pill composer; client 0.3.2"
git log --oneline -3
git diff --stat origin/main HEAD | tail -25
if [ "${DRYRUN:-0}" = "1" ]; then echo dryrun; exit 0; fi
git push origin "work:$BR"
