[app]
title = NEXUS AI
# Keep app.nexusai from the hardened main/#34 packaging identity.
package.name = nexusai
package.domain = app.nexusai
source.dir = .
source.include_exts = py,kv,png,jpg,json,xml,ttf
source.include_patterns = android/res/*,phone/assets/*
source.exclude_dirs = backend,nexus_core,nexus_ghost,tests,.github,.buildozer,.venv,scripts,_nexus_source
version = 0.3.4
android.numeric_version = 30400
requirements = python3,kivy==2.3.1,requests,charset-normalizer==3.4.4,tzdata
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 35
android.minapi = 24
android.archs = arm64-v8a,x86_64
# Stable release APK output is signed with the owner-managed P4A_RELEASE_* keystore.
android.release_artifact = apk
android.accept_sdk_license = True
# Buildozer 1.6 stringifies 38.0.0-rc1 as 38.0.0rc1, which sdkmanager rejects.
# CI preinstalls build-tools;35.0.0 and this flag skips that RC upgrade.
android.skip_update = True
icon.filename = %(source.dir)s/phone/assets/nexus_icon.png
presplash.filename = %(source.dir)s/phone/assets/nexus_presplash.png
android.presplash_color = #0B0A10
# Emulator HTTP only via network_security_config (not global cleartext).
android.extra_manifest_application_arguments = %(source.dir)s/android/extra_manifest_application_arguments.txt
android.add_resources = %(source.dir)s/android/res

p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
