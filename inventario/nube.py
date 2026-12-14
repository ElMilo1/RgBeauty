"""
Copia del inventario en Cloud Firestore (Firebase).

MySQL es la base principal. Después de que una operación se confirma en MySQL
(transaction.on_commit), este módulo escribe el mismo dato en Firestore:

    Usuarios           -> usuarios/{idUsuarios}            (sin la contraseña)
    Productos          -> productos/{idProductos}
    Auditoria_registro -> auditoria_registro/{idAuditoria_registro}
    Auditoria_edicion  -> auditoria_edicion/{idAuditoria}

Si Firestore falla, la operación ya quedó guardada en MySQL: el error se anota
en el log y `python manage.py sincronizar_firebase` deja ambas bases iguales.
Con RG_FIREBASE sin definir no se hace nada (la app funciona solo con MySQL).
"""

import logging
from datetime import datetime, time, timezone as tz

from django.conf import settings
from django.db import transaction

log = logging.getLogger("inventario.nube")

COL_USUARIOS = "usuarios"
COL_PRODUCTOS = "productos"
COL_REGISTRO = "auditoria_registro"
COL_EDICION = "auditoria_edicion"

_cliente = None
# Las escrituras corren dentro de la petición del usuario: si Firestore no responde,
# se corta a los 10 segundos y la pantalla sigue (idea de la versión local del equipo).
TIEMPO_MAX = 10


def activo():
    return bool(getattr(settings, "RG_FIREBASE", False))


def cliente():
    """Cliente de Firestore (se crea una sola vez). Devuelve None si está apagado."""
    global _cliente
    if not activo():
        return None
    if _cliente is None:
        import firebase_admin
        from firebase_admin import credentials, firestore

        if not firebase_admin._apps:
            cred = credentials.Certificate(str(settings.RG_FIREBASE_CREDENCIALES))
            firebase_admin.initialize_app(cred)
        _cliente = firestore.client()
    return _cliente


# --------------------------------------------------------------- documentos
def _marca_tiempo(valor):
    """DATETIME de MySQL -> Timestamp de Firestore (datetime con zona, en UTC)."""
    if valor is None:
        return None
    if not isinstance(valor, datetime):  # fecha sin hora (bases antiguas)
        valor = datetime.combine(valor, time.min)
    if valor.tzinfo is None:
        from django.utils import timezone

        valor = timezone.make_aware(valor)
    return valor.astimezone(tz.utc)


def _ahora():
    return datetime.now(tz.utc)


def doc_usuario(u):
    # La contraseña (hash bcrypt) no sale de MySQL.
    return {"id": u.id, "nombre": u.nombre, "email": u.email, "rol": u.rol,
            "sincronizado_en": _ahora()}


def doc_producto(p):
    return {
        "id": p.id,
        "codigo": p.codigo,
        "nombre": p.nombre,
        "marca": p.marca,
        "descripcion": p.descripcion,
        "stock_actual": p.stock_actual,
        "fecha_vencimiento": p.fecha_vencimiento.isoformat(),
        "fecha_compra": p.fecha_compra.isoformat() if p.fecha_compra else None,
        "fecha_elaboracion": p.fecha_elaboracion.isoformat() if p.fecha_elaboracion else None,
        "esta_bloqueado": bool(p.esta_bloqueado),
        "sincronizado_en": _ahora(),
    }


def _referencias(registro):
    """Claves foráneas (como en MySQL) más una copia del nombre para leer sin joins."""
    u, p = registro.usuario, registro.producto
    return {
        "usuario_id": u.id if u else None,
        "usuario_nombre": u.nombre if u else None,
        "producto_id": p.id if p else None,
        "producto_codigo": p.codigo if p else None,
        "producto_nombre": p.nombre if p else None,
    }


def doc_registro(r):
    return {"id": r.id, "cantidad_registrada": r.cantidad_registrada,
            "fecha_registro": _marca_tiempo(r.fecha_registro), "observacion": r.observacion,
            **_referencias(r), "sincronizado_en": _ahora()}


def doc_edicion(a):
    return {"id": a.id, "cantidad_ajustada": a.cantidad_ajustada,
            "fecha_ajuste": _marca_tiempo(a.fecha_ajuste), "motivo": a.motivo,
            **_referencias(a), "sincronizado_en": _ahora()}


# --------------------------------------------------------------- escritura
def _seguro(accion, descripcion):
    """Ejecuta la escritura sin que un fallo de Firestore afecte a la app."""
    try:
        db = cliente()
        if db is not None:
            accion(db)
    except Exception:  # noqa: BLE001 - Firestore nunca debe tumbar la operación
        log.exception("Firebase: no se pudo %s. Ejecuta sincronizar_firebase para corregirlo.", descripcion)


def _al_confirmar(funcion, descripcion):
    """Programa la escritura para cuando MySQL confirme la transacción."""
    if activo():
        transaction.on_commit(lambda: _seguro(funcion, descripcion))


def guardar_usuario(u):
    doc = doc_usuario(u)
    _al_confirmar(lambda db: db.collection(COL_USUARIOS).document(str(u.id)).set(doc, timeout=TIEMPO_MAX),
                  f"copiar el usuario {u.id}")


def guardar_producto(p, registro=None, edicion=None):
    """Copia el producto y, si viene, el registro de auditoría de la misma operación."""
    docs = [(COL_PRODUCTOS, p.id, doc_producto(p))]
    if registro is not None:
        docs.append((COL_REGISTRO, registro.id, doc_registro(registro)))
    if edicion is not None:
        docs.append((COL_EDICION, edicion.id, doc_edicion(edicion)))

    def escribir(db):
        lote = db.batch()
        for col, ident, doc in docs:
            lote.set(db.collection(col).document(str(ident)), doc)
        lote.commit(timeout=TIEMPO_MAX)

    _al_confirmar(escribir, f"copiar el producto {p.id}")


def borrar_producto(producto_id):
    """Igual que ON DELETE SET NULL: se borra el producto y sus auditorías quedan con producto_id null."""
    def escribir(db):
        lote = db.batch()
        lote.delete(db.collection(COL_PRODUCTOS).document(str(producto_id)))
        for col in (COL_REGISTRO, COL_EDICION):
            for snap in db.collection(col).where("producto_id", "==", producto_id).stream(timeout=TIEMPO_MAX):
                lote.update(snap.reference, {"producto_id": None, "sincronizado_en": _ahora()})
        lote.commit(timeout=TIEMPO_MAX)

    _al_confirmar(escribir, f"borrar el producto {producto_id}")


# --------------------------------------------------------------- sincronización completa
def sincronizar(purgar=False, salida=print):
    """Copia todo MySQL a Firestore. Con purgar=True borra los documentos que ya no existen en MySQL."""
    from .models import AuditoriaEdicion, AuditoriaRegistro, Producto, Usuario

    db = cliente()
    if db is None:
        raise RuntimeError("Firebase está desactivado: define RG_FIREBASE=1.")
    fuentes = [
        (COL_USUARIOS, Usuario.objects.all(), doc_usuario),
        (COL_PRODUCTOS, Producto.objects.all(), doc_producto),
        (COL_REGISTRO, AuditoriaRegistro.objects.select_related("usuario", "producto"), doc_registro),
        (COL_EDICION, AuditoriaEdicion.objects.select_related("usuario", "producto"), doc_edicion),
    ]
    for col, consulta, convertir in fuentes:
        ids = set()
        lote, pendientes = db.batch(), 0
        for fila in consulta.iterator():
            ids.add(str(fila.id))
            lote.set(db.collection(col).document(str(fila.id)), convertir(fila))
            pendientes += 1
            if pendientes == 400:  # Firestore acepta hasta 500 escrituras por lote
                lote.commit()
                lote, pendientes = db.batch(), 0
        if pendientes:
            lote.commit()
        borrados = 0
        if purgar:
            for ref in db.collection(col).list_documents():
                if ref.id not in ids:
                    ref.delete()
                    borrados += 1
        salida(f"{col}: {len(ids)} documentos copiados" + (f", {borrados} borrados" if purgar else ""))


def comparar():
    """Cantidad de filas en MySQL y de documentos en Firestore por colección."""
    from .models import AuditoriaEdicion, AuditoriaRegistro, Producto, Usuario

    db = cliente()
    if db is None:
        raise RuntimeError("Firebase está desactivado: define RG_FIREBASE=1.")
    pares = [(COL_USUARIOS, Usuario), (COL_PRODUCTOS, Producto),
             (COL_REGISTRO, AuditoriaRegistro), (COL_EDICION, AuditoriaEdicion)]
    resultado = []
    for col, modelo in pares:
        en_nube = db.collection(col).count().get()[0][0].value
        resultado.append((col, modelo.objects.count(), int(en_nube)))
    return resultado
