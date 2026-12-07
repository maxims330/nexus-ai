# Stable Android signing for NEXUS

## Why this is required

The GitHub Actions runners are temporary. Each `buildozer android debug` run
can create a different debug signing certificate. Android refuses to update an
installed package when the signing certificate changes, even when the package
name and version are otherwise correct.

The normal debug APK remains available for CI. A separate stable release APK is
built only when the two repository secrets below exist. The workflow verifies
the APK certificate fingerprint against the configured keystore before upload.

## One-time setup in GitHub Codespaces

Open the repository in Codespaces, open its terminal, and run:

```bash
bash scripts/setup_android_signing.sh
```

The script creates a private PKCS#12 signing key at
`nexus-ai-release.p12` in the repository workspace inside the Codespace and uses the
authenticated GitHub CLI to save it directly as repository Actions secrets.
It does not print the private key or password. If the file already exists, the
script verifies and reuses that exact key instead of generating a replacement.

Download a secure backup of that keystore from the Codespace and keep it
somewhere private. If both the file and the GitHub secret are lost, future APK
updates signed with that key will no longer install over the current app.

The script creates these repository secrets:

- `NEXUS_ANDROID_KEYSTORE_BASE64`
- `NEXUS_ANDROID_KEYSTORE_PASSWORD`
- `NEXUS_ANDROID_CERT_SHA256` (repository Actions variable, not a secret)

If the repository already has a signing secret but the local keystore backup is
missing, the script stops instead of generating a replacement key. It also
compares the local key's certificate fingerprint with the repository's
readable `NEXUS_ANDROID_CERT_SHA256` variable before changing any secrets.
Restore the original `nexus-ai-release.p12` backup if the fingerprint differs.
This prevents a new Codespace or stale backup from silently changing the APK
signing identity.

Do not commit the keystore or its Base64 contents.

## Android version code

The APK uses `android.numeric_version = 30400` independently of the visible
`0.3.4` version name. Increase the numeric version code for every published
update; Android uses it to decide whether an installed package can be upgraded.
The build workflow verifies both values in the generated APK.

## Build behavior

- Without both secrets, CI produces a debug APK for automated smoke tests only.
  Its signature is ephemeral and it must not be treated as an update package.
- With both secrets, CI additionally produces `nexus-ai-stable-apk`, signed
  with the persistent key and checked with Android `apksigner`.
- The emulator smoke test prefers the stable APK when it exists.

## Existing installation warning

The previously generated debug APKs have different signing certificates.
A stable release APK cannot update an app signed with one of those unavailable
ephemeral keys. The old installation may need to be uninstalled once before
the first stable APK is installed. Uninstalling can erase local app data, so
export or preserve anything important first. After the stable APK is installed,
future builds using the same keystore can update it normally.
