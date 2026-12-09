
[app]
title = NEXUS AI
package.name = nexusai
package.domain = app.nexusai
icon.filename = %(source.dir)s/assets/nexus_icon.png
presplash.filename = %(source.dir)s/assets/nexus_background.png
android.presplash_color = #0A0E12
source.dir = .
source.include_exts = py,kv,png,jpg,json
source.include_patterns = assets/*,nexus_ui/*
source.exclude_dirs = backend,nexus_core,tests,scripts,.github,.buildozer,.venv,verified-packages,grok-transfer
version = 0.4.0
requirements = python3,kivy==2.3.2,requests,charset-normalizer==3.4.4,urllib3,idna,certifi
orientation = portrait
fullscreen = 1
android.permissions = INTERNET
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
# Buildozer 1.6 stringifies 38.0.0-rc1 as 38.0.0rc1, which sdkmanager rejects
# ("Failed to find package build-tools;38.0.0rc1" -> "Aidl not found").
# CI preinstalls build-tools;35.0.0 and this flag skips that RC upgrade (same as main).
android.skip_update = True

p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
