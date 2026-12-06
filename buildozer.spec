
[app]
title = NEXUS AI
package.name = nexusai
package.domain = org.example
source.dir = .
source.include_exts = py,kv,png,jpg,json
source.exclude_dirs = backend,nexus_core,tests,.github,.buildozer,.venv,android
version = 0.1.0
requirements = python3,kivy==2.3.1,requests,charset-normalizer==3.4.4
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
# Prevent Buildozer from selecting the newest RC build-tools package.
# packaging.version stringifies 38.0.0-rc1 as 38.0.0rc1, which sdkmanager rejects.
# CI preinstalls stable build-tools;35.0.0 and points Buildozer at that SDK.
android.skip_update = True
# Allow emulator default http://10.0.2.2 during local development.
# Production Render URLs must still use HTTPS in app settings.
android.extra_manifest_application_arguments = %(source.dir)s/android/extra_manifest_application_arguments.txt

p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
