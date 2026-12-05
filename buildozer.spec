
[app]
title = NEXUS AI
package.name = mobile
package.domain = app.nexusai
icon.filename = %(source.dir)s/assets/nexus_icon.png
presplash.filename = %(source.dir)s/assets/nexus_background.png
android.presplash_color = #09051F
source.dir = .
source.include_exts = py,kv,png,jpg,json
source.include_patterns = assets/*,nexus_ui/*
source.exclude_dirs = backend,nexus_core,nexus_ghost,tests,scripts,.github,.buildozer,.venv,verified-packages,grok-transfer
version = 1.0.9
requirements = python3,kivy==2.3.2,requests,charset-normalizer==3.4.4,urllib3,idna,certifi
orientation = portrait
fullscreen = 1
android.permissions = INTERNET
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
# CI installs stable SDK packages in Buildozer's own SDK root.
android.skip_update = True

p4a.branch = master

[buildozer]
log_level = 2
warn_on_root = 1
