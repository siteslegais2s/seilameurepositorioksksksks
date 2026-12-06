[app]
title = imporblox
package.name = imporblox
package.domain = org.avatartools
source.dir = .
source.include_exts = py,png,kv
source.exclude_dirs = .github,dist,build,bin
source.exclude_patterns = desktop_app.py,build_exe.bat
version = 1.0
requirements = python3,kivy==2.3.1,pillow,certifi,android
orientation = portrait
icon.filename = %(source.dir)s/assets/icon.png
presplash.filename = %(source.dir)s/assets/icon.png
android.presplash_color = #0e1016
fullscreen = 0
android.permissions = INTERNET,WRITE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE
android.api = 34
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.allow_backup = True
p4a.branch = master

[buildozer]
log_level = 2
warn_on_root = 0
