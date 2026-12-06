[app]
title = NEXUS AI
package.name = nexusai
package.domain = app.nexusai
source.dir = .
source.include_exts = py,kv,png,jpg,json
source.exclude_dirs = backend,nexus_core,tests,.github,.buildozer,.venv,android
version = 0.2.1
requirements = python3,kivy==2.3.1,requests,charset-normalizer==3.4.4
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
# Buildozer 1.6 stringifies 38.0.0-rc1 as 38.0.0rc1, which sdkmanager rejects.
# CI preinstalls build-tools;35.0.0 and this flag skips that RC upgrade.
android.skip_update = True
# Emulator and LAN use http://. Production Render URLs must be https://.
android.extra_manifest_application_arguments = %(source.dir)s/android/extra_manifest_application_arguments.txt

p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
