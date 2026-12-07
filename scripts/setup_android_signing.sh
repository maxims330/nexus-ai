#!/usr/bin/env bash
set -euo pipefail
umask 077

REPO="maxims330/nexus-ai"
KEYSTORE="$PWD/nexus-ai-release.p12"
PASSWORD=""

cleanup() {
  unset PASSWORD KEYSTORE NEXUS_KEYSTORE_PASSWORD
}
trap cleanup EXIT

command -v keytool >/dev/null || { echo "keytool is required (use GitHub Codespaces with Java installed)." >&2; exit 1; }
command -v gh >/dev/null || { echo "GitHub CLI (gh) is required." >&2; exit 1; }
gh auth status >/dev/null

if [ ! -e "$KEYSTORE" ]; then
  # Never rotate the signing identity just because a new Codespace lacks the
  # local backup. Repository secrets are write-only, so only check their names.
  EXISTING_SECRETS="$(gh secret list --repo "$REPO" --json name --jq '.[].name')" || {
    echo "Could not verify existing GitHub signing secrets; refusing to create a new key." >&2
    exit 1
  }
  if printf '%s\n' "$EXISTING_SECRETS" | grep -Fxq "NEXUS_ANDROID_KEYSTORE_BASE64"; then
    echo "An existing NEXUS signing key is stored in GitHub, but its local backup is missing." >&2
    echo "Restore the original nexus-ai-release.p12 backup before continuing. Refusing to replace the key." >&2
    exit 1
  fi
fi

if [ -e "$KEYSTORE" ]; then
  echo "Found the existing NEXUS signing key. It will be reused, not replaced."
  read -r -s -p "Enter its keystore password: " PASSWORD
  printf '\n'
  export NEXUS_KEYSTORE_PASSWORD="$PASSWORD"
  keytool -list -alias nexus-ai -keystore "$KEYSTORE" -storepass:env NEXUS_KEYSTORE_PASSWORD >/dev/null
else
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
fi

chmod 600 "$KEYSTORE"
base64 -w0 "$KEYSTORE" | gh secret set NEXUS_ANDROID_KEYSTORE_BASE64 --repo "$REPO"
printf '%s' "$PASSWORD" | gh secret set NEXUS_ANDROID_KEYSTORE_PASSWORD --repo "$REPO"
CERT_SHA="$(keytool -exportcert -alias nexus-ai -keystore "$KEYSTORE" -storepass:env NEXUS_KEYSTORE_PASSWORD | sha256sum | awk '{print $1}')"
printf '%s' "$CERT_SHA" | gh variable set NEXUS_ANDROID_CERT_SHA256 --repo "$REPO"
echo "Stable Android signing secrets and certificate fingerprint saved to $REPO."
echo "Private key backup: $KEYSTORE"
echo "Keep that file safe. Future APK updates depend on this exact key."
