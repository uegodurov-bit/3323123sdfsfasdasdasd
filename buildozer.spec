[app]

# Название приложения на экране смартфона
title = Mira

# Имя пакета и домен
package.name = miraassistant
package.domain = ai.mira.assistant

# Исходники и расширения файлов
source.dir = .
source.include_exts = py,png,jpg,kv,ttf

# Версия приложения
version = 1.0.0

# Зависимости Python (без тяжёлых пакетов вроде pydantic/grpc)
requirements = python3,kivy==2.3.1,kivymd==2.0.1,materialyoucolor,asynckivy,asyncgui,pillow

# Ориентация экрана
orientation = portrait
fullscreen = 0

# Разрешения Android
android.permissions = INTERNET,RECORD_AUDIO

# Целевая и минимальная версии Android API
android.api = 35
android.minapi = 24

# Архитектура процессора (современные Android-смартфоны)
android.archs = arm64-v8a

# Принять лицензии Android SDK автоматически при сборке
android.accept_sdk_license = True

# Версия андроид билд tools
android.build_tools_version = 34.0.0


[buildozer]

log_level = 2
warn_on_root = 1
