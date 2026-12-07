#!/usr/bin/env bash
set -euo pipefail
umask 077

REPO="maxims330/nexus-ai"
KEYSTORE_DIR="$HOME/.nexus-ai/keys"
KEYSTORE="$KEYSTORE_DIR/nexus-ai-release.p12"
PASSWORD=""

cleanup() {
  unset PASSWORD KEYSTORE NEXUS_KEYSTORE_PASSWORD
}
trap cleanup EXIT

mkdir -p "$KEYSTORE_DIR"
chmod 700 "$KEYSTORE_DIR"
if [ -e "$KEYSTORE" ]; then
  echo "A signing key already exists at $KEYSTORE. Refusing to replace it." >&2
  echo "Do not generate a new key for an app that already uses the existing one." >&2
  exit 1
fi

command -v keytool >/dev/null || { echo "keytool is required (use GitHub Codespaces with Java installed)." >&2; exit 1; }
command -v gh >/dev/null || { echo "GitHub CLI (gh) is required." >&2; exit 1; }
gh auth status >/dev/null

read -r -s -p "Create a strong keystore password (minimum 12 characters): " PASSWORD
printf '\n'
if [ "${#PASSWORD}" -lt 12 ]; then
  echo "Password must contain at least 12 characters." >&2
  exit 1
fi
read -r -s -p "Repeat keystore password: " CONFIRM
printf '\n'
if [ "$PASSWORD" != "$CONFIRM" ]; then
  echo "Passwords do not match." >&2
  exit 1
fi
unset CONFIRM
export NEXUS_KEYSTORE_PASSWORD="$PASSWORD"

keytool -genkeypair -v \
  -storetype PKCS12 \
  -keystore "$KEYSTORE" \
  -alias nexus-ai \
  -keyalg RSA \
  -keysize 3072 \
  -validity 10000 \
  -dname "CN=NEXUS AI, O=NEXUS AI, C=PL" \
  -storepass:env NEXUS_KEYSTORE_PASSWORD \
  -keypass:env NEXUS_KEYSTORE_PASSWORD

base64 -w0 "$KEYSTORE" | gh secret set NEXUS_ANDROID_KEYSTORE_BASE64 --repo "$REPO"
printf '%s' "$PASSWORD" | gh secret set NEXUS_ANDROID_KEYSTORE_PASSWORD --repo "$REPO"
echo "Stable Android signing secrets saved to $REPO."
echo "Keep a secure backup of your keystore. Future APK updates depend on this exact key."
