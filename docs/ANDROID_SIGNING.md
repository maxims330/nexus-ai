# Stable Android signing for NEXUS

## Why this is required

GitHub Actions runners are temporary. Every `buildozer android debug` run
creates a new debug signing certificate. Android refuses to update an
installed package when the signing certificate changes, even when the package
name and version are otherwise correct.

The debug APK stays available for CI smoke tests. A separate **stable release
APK** (`nexus-ai-stable-apk` artifact, signed with a persistent key) is built
only when the signing secrets below exist.

## What the workflow expects

| Kind | Name | Content |
|------|------|---------|
| Actions **secret** | `NEXUS_ANDROID_KEYSTORE_BASE64` | the PKCS#12 keystore, single-line base64 |
| Actions **secret** | `NEXUS_ANDROID_KEYSTORE_PASSWORD` | the keystore password (store and key password are the same) |
| Actions **variable** | `NEXUS_ANDROID_CERT_SHA256` | lowercase hex SHA-256 of the DER certificate |

The key alias must be `nexus-ai`.
Pages: <https://github.com/maxims330/nexus-ai/settings/secrets/actions> and
<https://github.com/maxims330/nexus-ai/settings/variables/actions>.

## One-time setup (any machine with Java `keytool` and an authenticated `gh`)

```bash
bash scripts/setup_android_signing.sh
```

The script creates `nexus-ai-release.p12` (RSA 3072, alias `nexus-ai`, valid
10000 days), saves the two secrets and the variable with the GitHub CLI, and
never prints the key or password. If the file already exists it verifies and
reuses it instead of generating a replacement. To adopt a key generated
elsewhere:

```bash
NEXUS_KEYSTORE_FILE=/path/nexus-ai-release.p12 \
NEXUS_KEYSTORE_PASSWORD_FILE=/path/password.txt \
bash scripts/setup_android_signing.sh
```

You can also add the three values by hand on the GitHub settings pages above.

Keep a private backup of `nexus-ai-release.p12` and its password. If both the
file and the GitHub secret are lost, APKs signed by a new key will no longer
install over the current app. Never commit the keystore or its base64 form
(`*.p12`, `*.jks` and `*.keystore` are git-ignored).

The script refuses to overwrite an existing signing identity: if a secret
exists but the pinned fingerprint or local backup is missing/different, it
stops.

## Build behavior of `build-apk.yml`

| State | Result |
|-------|--------|
| None of the 3 values set | Build is green, only the CI debug APK (`nexus-ai-debug-apk`) is produced. A notice says signing is not configured. |
| All 3 set and correct | After the debug build the workflow runs `buildozer android release`, checks package/version/ABIs, not-debuggable, and that the `apksigner` certificate equals both the keystore certificate and `NEXUS_ANDROID_CERT_SHA256`; uploads `nexus-ai-stable-apk` (30 days). The emulator smoke test then installs and launches the **stable** APK. |
| Only some set | Build fails with a clear error (prevents silently shipping unsigned/unpinned builds). |
| All set but password/keystore/fingerprint mismatch | Build fails before the long release build. |

Manual check without any secrets: run the workflow via *Run workflow* with
`signing_selftest` enabled. It signs a release APK with a throwaway key
created inside the runner and applies the same checks, but uploads nothing
as the stable artifact.

## Existing installation warning

Previously installed debug APKs are signed with unavailable ephemeral keys, so
the first stable APK cannot update them. Uninstall the old NEXUS once (this
erases local app data), install the stable APK, and every later stable build
will update in place with history and settings preserved.
