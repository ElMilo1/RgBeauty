"""
Inicio de sesión contra la tabla Usuarios con contraseñas bcrypt
(mismo hash que auth.py del proyecto original, así que sirven los usuarios
ya creados desde Streamlit).
"""

from functools import wraps

import bcrypt
from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.shortcuts import redirect

from .models import Usuario

CLAVE_SESION = "rg_usuario_id"


# --- auth.py ----------------------------------------------------------------
def hashear_contrasena(password):
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verificar_contrasena(password, hashed):
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


# --- Sesión -----------------------------------------------------------------
# Hash de relleno: si el correo no existe se verifica igual contra este valor,
# para que la respuesta tarde lo mismo y no delate qué correos están registrados.
_HASH_RELLENO = bcrypt.hashpw(b"relleno-rgbeauty", bcrypt.gensalt()).decode()


def autenticar(email, password):
    email = (email or "").strip().lower()
    for usuario in Usuario.objects.all():
        if usuario.email.strip().lower() == email:
            return usuario if verificar_contrasena(password, usuario.contrasena) else None
    verificar_contrasena(password, _HASH_RELLENO)
    return None


# --- Límite de intentos fallidos ---------------------------------------------
def _clave_intentos(request, email):
    ip = request.META.get("REMOTE_ADDR", "")
    return f"rg-acceso:{(email or '').strip().lower()}:{ip}"


def acceso_bloqueado(request, email):
    return cache.get(_clave_intentos(request, email), 0) >= settings.RG_MAX_INTENTOS


def registrar_fallo(request, email):
    clave = _clave_intentos(request, email)
    intentos = cache.get(clave, 0) + 1
    cache.set(clave, intentos, settings.RG_BLOQUEO_SEGUNDOS)  # cada fallo reinicia la espera
    return intentos


def limpiar_fallos(request, email):
    cache.delete(_clave_intentos(request, email))


def iniciar_sesion(request, usuario, recordar=False):
    request.session.cycle_key()
    request.session[CLAVE_SESION] = usuario.id
    if not recordar:
        request.session.set_expiry(0)  # termina al cerrar el navegador


def cerrar_sesion(request):
    request.session.flush()


def usuario_actual(request):
    if not hasattr(request, "_rg_usuario"):
        uid = request.session.get(CLAVE_SESION)
        request._rg_usuario = Usuario.objects.filter(id=uid).first() if uid else None
    return request._rg_usuario


def requiere_sesion(vista):
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        usuario = usuario_actual(request)
        if usuario is None:
            return redirect(f"/acceso/?siguiente={request.get_full_path()}")
        request.usuario = usuario
        return vista(request, *args, **kwargs)

    return envoltura


def requiere_admin(vista):
    @wraps(vista)
    @requiere_sesion
    def envoltura(request, *args, **kwargs):
        if not request.usuario.es_admin:
            messages.error(request, "Esta sección es solo para administradores.")
            return redirect("inventario:resumen")
        return vista(request, *args, **kwargs)

    return envoltura


def contexto_usuario(request):
    from django.conf import settings
    from django.utils import timezone

    return {
        "usuario": usuario_actual(request),
        "sede": settings.RG_SEDE,
        "rg_hoy": timezone.localdate(),
        "rg_stock_critico": settings.RG_STOCK_CRITICO,
        "rg_dias_aviso": settings.RG_DIAS_AVISO,
    }
