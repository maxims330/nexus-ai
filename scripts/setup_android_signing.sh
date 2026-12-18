#!/usr/bin/env bash
set -euo pipefail
umask 077

REPO="maxims330/nexus-ai"
# Optional overrides (used to adopt an already generated key instead of creating one):
#   NEXUS_KEYSTORE_FILE           path to an existing nexus-ai-release.p12
#   NEXUS_KEYSTORE_PASSWORD_FILE  file holding its password (otherwise you are prompted)
KEYSTORE="${NEXUS_KEYSTORE_FILE:-$PWD/nexus-ai-release.p12}"
PASSWORD=""

cleanup() {
  unset PASSWORD KEYSTORE NEXUS_KEYSTORE_PASSWORD
}
trap cleanup EXIT

command -v keytool >/dev/null || { echo "keytool is required (use GitHub Codespaces with Java installed)." >&2; exit 1; }
command -v gh >/dev/null || { echo "GitHub CLI (gh) is required." >&2; exit 1; }
gh auth status >/dev/null

# GitHub secrets are write-only. Check the secret name and readable
# certificate pin before making any change to the stored signing identity.
EXISTING_SECRETS="$(gh secret list --repo "$REPO" --json name --jq '.[].name')" || {
  echo "Could not verify existing GitHub signing secrets; refusing to continue." >&2
  exit 1
}
HAS_KEY_SECRET=false
if printf '%s\n' "$EXISTING_SECRETS" | grep -Fxq "NEXUS_ANDROID_KEYSTORE_BASE64"; then
  HAS_KEY_SECRET=true
fi
EXISTING_CERT_SHA=""
if gh variable get NEXUS_ANDROID_CERT_SHA256 --repo "$REPO" --json value --jq '.value' >/dev/null 2>&1; then
  EXISTING_CERT_SHA="$(gh variable get NEXUS_ANDROID_CERT_SHA256 --repo "$REPO" --json value --jq '.value')" || {
    echo "Could not read the existing certificate fingerprint; refusing to continue." >&2
    exit 1
  }
fi
if [ "$HAS_KEY_SECRET" = true ] && [ -z "$EXISTING_CERT_SHA" ]; then
  echo "The repository has a signing key secret but no certificate fingerprint." >&2
  echo "Restore the matching fingerprint or verify the original key manually. Refusing to overwrite it." >&2
  exit 1
fi
if [ "$HAS_KEY_SECRET" = false ] && [ -n "$EXISTING_CERT_SHA" ]; then
  echo "The repository has a certificate fingerprint but its signing key secret is missing." >&2
  echo "Restore the original key secret before continuing. Refusing to rotate the signing identity." >&2
  exit 1
fi

if [ ! -e "$KEYSTORE" ] && [ "$HAS_KEY_SECRET" = true ]; then
  echo "An existing NEXUS signing key is stored in GitHub, but its local backup is missing." >&2
  echo "Restore the original nexus-ai-release.p12 backup before continuing. Refusing to replace the key." >&2
  exit 1
fi

if [ -e "$KEYSTORE" ]; then
  echo "Found the existing NEXUS signing key. It will be reused, not replaced."
  if [ -n "${NEXUS_KEYSTORE_PASSWORD_FILE:-}" ]; then
    PASSWORD="$(cat "$NEXUS_KEYSTORE_PASSWORD_FILE")"
  else
    read -r -s -p "Enter its keystore password: " PASSWORD
    printf '\n'
  fi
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
CERT_SHA="$(keytool -exportcert -alias nexus-ai -keystore "$KEYSTORE" -storepass:env NEXUS_KEYSTORE_PASSWORD | sha256sum | awk '{print $1}')"
if [ "$HAS_KEY_SECRET" = true ] && [ "$CERT_SHA" != "$EXISTING_CERT_SHA" ]; then
  echo "The local keystore fingerprint does not match the repository's existing signing identity." >&2
  echo "Restore the original nexus-ai-release.p12 backup. Refusing to overwrite GitHub secrets." >&2
  exit 1
fi

base64 -w0 "$KEYSTORE" | gh secret set NEXUS_ANDROID_KEYSTORE_BASE64 --repo "$REPO"
printf '%s' "$PASSWORD" | gh secret set NEXUS_ANDROID_KEYSTORE_PASSWORD --repo "$REPO"
printf '%s' "$CERT_SHA" | gh variable set NEXUS_ANDROID_CERT_SHA256 --repo "$REPO"
echo "Stable Android signing secrets and certificate fingerprint saved to $REPO."
echo "Private key backup: $KEYSTORE"
echo "Keep that file safe. Future APK updates depend on this exact key."
