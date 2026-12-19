[app]
title = NEXUS AI
# One app: package app.nexusai.nexusai (same as main <= 0.4.0, installs over it
# when the signing key matches). Client = root main.py + nexus_ui/ (v6 design).
package.name = nexusai
package.domain = app.nexusai
icon.filename = %(source.dir)s/assets/nexus_icon.png
presplash.filename = %(source.dir)s/assets/nexus_background.png
android.presplash_color = #09070E
source.dir = .
source.include_exts = py,kv,png,jpg,json,xml
source.include_patterns = assets/*,nexus_ui/*,android/res/*
# phone/ is main's previous client (kept in the repo for reference/tests, not shipped).
source.exclude_dirs = backend,nexus_core,nexus_ghost,phone,tests,scripts,docs,app,public,.github,.buildozer,.venv,_nexus_source,verified-packages,grok-transfer
version = 0.4.2
requirements = python3,kivy==2.3.1,requests,charset-normalizer==3.4.4,urllib3,idna,certifi,tzdata,pyjnius
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 35
android.minapi = 24
# arm64-v8a = phones; x86_64 = CI emulator smoke.
android.archs = arm64-v8a,x86_64
android.accept_sdk_license = True
# Buildozer 1.6 stringifies 38.0.0-rc1 as 38.0.0rc1, which sdkmanager rejects
# ("Failed to find package build-tools;38.0.0rc1" -> "Aidl not found").
# CI preinstalls build-tools;35.0.0 and this flag skips that RC upgrade.
android.skip_update = True
# Stable release APK is signed with the owner-managed P4A_RELEASE_* keystore (see docs/ANDROID_SIGNING.md).
android.release_artifact = apk
# Emulator HTTP only via network_security_config (not global cleartext).
android.extra_manifest_application_arguments = %(source.dir)s/android/extra_manifest_application_arguments.txt
android.add_resources = %(source.dir)s/android/res

p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
