
[app]
title = NEXUS AI
package.name = nexusai
package.domain = org.example
icon.filename = %(source.dir)s/assets/nexus_icon.png
presplash.filename = %(source.dir)s/assets/nexus_background.png
android.presplash_color = #0A0E12
source.dir = .
source.include_exts = py,kv,png,jpg,json
source.include_patterns = assets/*,nexus_ui/*
source.exclude_dirs = backend,nexus_core,tests,scripts,.github,.buildozer,.venv,verified-packages,grok-transfer
version = 1.0.3
requirements = python3,kivy==2.3.2,requests,charset-normalizer==3.4.4,urllib3,idna,certifi
orientation = portrait
fullscreen = 1
android.permissions = INTERNET,READ_EXTERNAL_STORAGE,READ_MEDIA_IMAGES,READ_MEDIA_DOCUMENTS
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True

p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
