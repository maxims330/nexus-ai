[app]
title = NEXUS AI
package.name = nexusai
package.domain = org.example
source.dir = .
source.include_exts = py,kv,png,jpg,json
version = 0.1.0
requirements = python3,kivy==2.3.1,requests
orientation = portrait
fullscreen = 0
android.permissions = INTERNET
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
