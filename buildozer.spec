
[app]
title = NEXUS AI
package.name = nexusai
package.domain = org.example
source.dir = .
source.include_exts = py,kv,png,jpg,json
source.exclude_dirs = backend,nexus_core,tests,.github,.buildozer,.venv
version = 0.1.0
requirements = python3,kivy==2.3.1,requests,charset-normalizer==3.4.4
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True

p4a.branch = develop

[buildozer]
log_level = 2
warn_on_root = 1
