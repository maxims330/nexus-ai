
[app]
title = NEXUS AI
package.name = nexusai
package.domain = org.example
icon.filename = %(source.dir)s/assets/nexus_icon.png
source.dir = .
source.include_exts = py,kv,png,jpg,json,webp
source.exclude_dirs = backend,nexus_core,tests,scripts,.github,.buildozer,.venv,verified-packages
version = 0.3.0
requirements = python3,kivy==2.3.2,requests,charset-normalizer==3.4.4,plyer
presplash.filename = %(source.dir)s/assets/nexus_presplash.png
orientation = portrait
fullscreen = 0
android.permissions = INTERNET, RECORD_AUDIO
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True

p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
