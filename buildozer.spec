
[app]
title = NEXUS AI
package.name = nexusai
package.domain = app.nexusai
source.dir = .
source.include_exts = py,kv,png,jpg,json,xml
source.include_patterns = android/res/*
source.exclude_dirs = backend,nexus_core,nexus_ghost,tests,.github,.buildozer,.venv,scripts
version = 0.2.1
requirements = python3,kivy==2.3.1,requests,charset-normalizer==3.4.4
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
# Prevent Buildozer from selecting the newest RC build-tools package.
android.skip_update = True
# Emulator HTTP only via network_security_config (not global cleartext).
android.extra_manifest_application_arguments = %(source.dir)s/android/extra_manifest_application_arguments.txt
android.add_resources = %(source.dir)s/android/res

p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
