[app]
title = NEXUS AI
# Keep app.nexusai from the hardened main/#34 packaging identity.
package.name = nexusai
package.domain = app.nexusai
source.dir = .
source.include_exts = py,kv,png,jpg,json,xml,svg
source.include_patterns = android/res/*,assets/*,nexus_ui/*
source.exclude_dirs = backend,nexus_core,nexus_ghost,phone,tests,.github,.buildozer,.venv,scripts,_nexus_source,docs,verified-packages,app,public
version = 0.4.5
requirements = python3,kivy==2.3.2,requests,charset-normalizer==3.4.4,urllib3,idna,certifi
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 35
android.minapi = 24
# Keep x86_64 for CI emulator smoke alongside phone arm64.
android.archs = arm64-v8a,x86_64
android.accept_sdk_license = True
# Buildozer 1.6 stringifies 38.0.0-rc1 as 38.0.0rc1, which sdkmanager rejects.
# CI preinstalls build-tools;35.0.0 and this flag skips that RC upgrade.
android.skip_update = True
icon.filename = %(source.dir)s/assets/nexus_icon.png
presplash.filename = %(source.dir)s/assets/nexus_background.png
android.presplash_color = #0A0E12
# Emulator HTTP only via network_security_config (not global cleartext).
android.extra_manifest_application_arguments = %(source.dir)s/android/extra_manifest_application_arguments.txt
android.add_resources = %(source.dir)s/android/res

p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
