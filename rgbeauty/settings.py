"""
Configuración de RG Beauty · Gestión de inventario (Django 6.1).

Los secretos (clave de MySQL y SECRET_KEY) se leen desde variables de entorno
y no se guardan en el repositorio. Ver .env.example y README.md.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("RG_DEBUG", "1") == "1"
SECRET_KEY = os.environ.get("RG_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("Define RG_SECRET_KEY antes de ejecutar en producción.")
    SECRET_KEY = "solo-desarrollo-local-no-usar-en-produccion"
ALLOWED_HOSTS = os.environ.get("RG_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "inventario",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "rgbeauty.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.messages.context_processors.messages",
                "inventario.sesion.contexto_usuario",
            ],
        },
    },
]

WSGI_APPLICATION = "rgbeauty.wsgi.application"

# --- Base de datos -----------------------------------------------------------
# RG_DB=mysql  (por defecto) -> usa la base RGbeauty creada con "Script sql.sql"
# RG_DB=sqlite               -> archivo local para probar sin MySQL
if os.environ.get("RG_DB", "mysql") == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "rgbeauty_demo.sqlite3",
            "TIME_ZONE": "America/Santiago",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.environ.get("RG_DB_NAME", "RGbeauty"),
            "USER": os.environ.get("RG_DB_USER", "root"),
            "PASSWORD": os.environ.get("RG_DB_PASSWORD", ""),
            "HOST": os.environ.get("RG_DB_HOST", "localhost"),
            "PORT": os.environ.get("RG_DB_PORT", "3306"),
            "OPTIONS": {"charset": "utf8mb4"},
            # Fechas y horas de auditoría guardadas en hora local (legibles en Workbench)
            "TIME_ZONE": "America/Santiago",
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.AutoField"

# --- Sesión ------------------------------------------------------------------
# Sesión en cookie firmada: no crea tablas extra en la base RGbeauty.
SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # "Recordarme": 14 días
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
MESSAGE_STORAGE = "django.contrib.messages.storage.cookie.CookieStorage"

# --- Idioma y zona horaria ---------------------------------------------------
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True

# --- Archivos estáticos ------------------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# --- Reglas del negocio (mismas que en el diseño) ----------------------------
RG_SEDE = os.environ.get("RG_SEDE", "Estética · Sede principal")
RG_STOCK_CRITICO = 5      # Stock bajo: 5 unidades o menos en productos vigentes
RG_DIAS_AVISO = 30        # Aviso de vencimiento con 30 días de anticipación
RG_POR_PAGINA = 10
RG_MAX_INTENTOS = 5         # intentos fallidos de acceso antes de bloquear
RG_BLOQUEO_SEGUNDOS = 15 * 60  # duración del bloqueo

# --- Cloud Firestore (Firebase) ----------------------------------------------
# RG_FIREBASE=1 activa la copia en Firestore. La credencial es el JSON de la
# cuenta de servicio y nunca se sube al repositorio (ver docs/firebase.md).
RG_FIREBASE = os.environ.get("RG_FIREBASE", "0") == "1"
RG_FIREBASE_CREDENCIALES = os.environ.get(
    "RG_FIREBASE_CREDENCIALES", str(BASE_DIR / "firebase-credenciales.json")
)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"consola": {"class": "logging.StreamHandler"}},
    "loggers": {"inventario.nube": {"handlers": ["consola"], "level": "WARNING"}},
}

TEST_RUNNER = "inventario.test_runner.RunnerConTablas"
