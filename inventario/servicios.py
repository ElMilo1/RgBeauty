"""
Lógica de negocio portada desde crud.py.

Cada operación se ejecuta dentro de una transacción para que el producto y su
registro de auditoría se guarden juntos (o no se guarde ninguno).
"""

from dataclasses import dataclass

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from . import nube
from .models import AuditoriaEdicion, AuditoriaRegistro, Producto, Usuario, hoy
from .sesion import hashear_contrasena


def sincronizar_bloqueos():
    """Mantiene esta_bloqueado al día cuando una fecha de vencimiento ya pasó."""
    Producto.objects.vencidos().filter(esta_bloqueado=False).update(esta_bloqueado=True)
    Producto.objects.vigentes().filter(esta_bloqueado=True).update(esta_bloqueado=False)


def agregar_usuario(nombre, email, contrasena, rol):
    usuario = Usuario.objects.create(
        nombre=nombre.strip(),
        email=email.strip().lower(),
        contrasena=hashear_contrasena(contrasena),
        rol=rol,
    )
    nube.guardar_usuario(usuario)
    return usuario


@transaction.atomic
def agregar_producto(nombre, marca, descripcion, stock, fecha_vencimiento, usuario,
                     fecha_compra=None, fecha_elaboracion=None):
    producto = Producto.objects.create(
        nombre=nombre,
        marca=marca,
        descripcion=descripcion,
        stock_actual=stock,
        fecha_vencimiento=fecha_vencimiento,
        fecha_compra=fecha_compra,
        fecha_elaboracion=fecha_elaboracion,
        # Bloqueo únicamente si la fecha actual sobrepasa la de vencimiento
        esta_bloqueado=fecha_vencimiento < hoy(),
    )
    registro = AuditoriaRegistro.objects.create(
        cantidad_registrada=stock,
        fecha_registro=timezone.now(),
        observacion="Registro inicial",
        usuario=usuario,
        producto=producto,
    )
    nube.guardar_producto(producto, registro=registro)
    return producto


@transaction.atomic
def editar_producto(producto, nombre, marca, descripcion, usuario,
                    fecha_compra=None, fecha_elaboracion=None):
    """
    Edita los datos del producto. La fecha de vencimiento no se modifica, y las de
    compra y elaboración solo se completan si estaban vacías (no se reescriben).
    """
    producto.nombre = nombre
    producto.marca = marca
    producto.descripcion = descripcion
    producto.esta_bloqueado = producto.vencido
    campos = ["nombre", "marca", "descripcion", "esta_bloqueado"]
    for campo, valor in (("fecha_compra", fecha_compra), ("fecha_elaboracion", fecha_elaboracion)):
        if valor and getattr(producto, campo) is None:
            setattr(producto, campo, valor)
            campos.append(campo)
    producto.save(update_fields=campos)
    edicion = AuditoriaEdicion.objects.create(
        cantidad_ajustada=0,
        fecha_ajuste=timezone.now(),
        motivo="Edición de datos",
        producto=producto,
        usuario=usuario,
    )
    nube.guardar_producto(producto, edicion=edicion)
    return producto


class AjusteNoPermitido(Exception):
    pass


@transaction.atomic
def ajustar_stock(producto_id, variacion, motivo, usuario):
    """Suma o resta unidades y deja constancia en Auditoria_edicion."""
    producto = Producto.objects.select_for_update().get(id=producto_id)
    if producto.vencido:
        raise AjusteNoPermitido("Los productos vencidos no permiten ajustes de stock.")
    nuevo_stock = producto.stock_actual + variacion
    if nuevo_stock < 0:
        raise AjusteNoPermitido(
            f"No puedes restar más de las {producto.stock_actual} unidades disponibles."
        )
    producto.stock_actual = nuevo_stock
    producto.esta_bloqueado = False
    producto.save(update_fields=["stock_actual", "esta_bloqueado"])
    edicion = AuditoriaEdicion.objects.create(
        cantidad_ajustada=variacion,
        fecha_ajuste=timezone.now(),
        motivo=motivo,
        producto=producto,
        usuario=usuario,
    )
    nube.guardar_producto(producto, edicion=edicion)
    return producto


@transaction.atomic
def eliminar_producto(producto, usuario):
    """
    Borrado lógico: el producto sale del inventario (eliminado_en con la fecha y hora)
    pero la fila sigue en MySQL, así su registro y sus ajustes conservan el nombre,
    la marca y el código en la auditoría. La baja queda como un movimiento más, a
    nombre de quien eliminó, y retira las unidades que quedaban (stock a 0).
    """
    producto = Producto.objects.select_for_update().get(id=producto.id)
    retiradas = producto.stock_actual
    ahora = timezone.now()
    producto.stock_actual = 0
    producto.eliminado_en = ahora
    producto.save(update_fields=["stock_actual", "eliminado_en"])
    baja = AuditoriaEdicion.objects.create(
        cantidad_ajustada=-retiradas,
        fecha_ajuste=ahora,
        motivo=AuditoriaEdicion.MOTIVO_ELIMINACION,
        producto=producto,
        usuario=usuario,
    )
    nube.guardar_producto(producto, edicion=baja)
    return producto


def movimientos_de(producto):
    """Historial de ajustes con el stock antes y después de cada movimiento."""
    ajustes = list(
        producto.ediciones.exclude(cantidad_ajustada=0).select_related("usuario")
    )
    despues = producto.stock_actual
    for mov in ajustes:  # del más reciente al más antiguo
        mov.stock_despues = despues
        mov.stock_antes = despues - mov.cantidad_ajustada
        despues = mov.stock_antes
    return ajustes


@dataclass
class Cambio:
    """Una fila de la pantalla Auditoría: un cambio de stock de un producto."""
    fecha: object
    producto: object
    usuario: object
    variacion: int
    es_registro: bool
    id: int
    motivo: str = ""
    stock_antes: int | None = None
    stock_despues: int | None = None

    @property
    def cantidad(self):
        return abs(self.variacion)

    @property
    def es_baja(self):
        return self.motivo == AuditoriaEdicion.MOTIVO_ELIMINACION

    @property
    def tipo(self):
        if self.es_baja:
            return "Baja"
        return "Entrada" if self.variacion > 0 else "Salida" if self.variacion < 0 else "Sin cambio"

    @property
    def fecha_local(self):
        return timezone.localtime(self.fecha).date() if timezone.is_aware(self.fecha) else self.fecha.date()


def historial_auditoria():
    """
    Todos los cambios de stock del inventario (registros iniciales y ajustes),
    del más reciente al más antiguo, con el stock antes y después de cada uno.

    Auditoria_edicion guarda solo la variación (+2, −1...), así que el stock se
    reconstruye hacia atrás desde el stock actual de cada producto. El registro
    inicial siempre es 0 → cantidad registrada.
    """
    cambios = [
        Cambio(r.fecha_registro, r.producto, r.usuario, r.cantidad_registrada, True, r.id,
               r.observacion or "Registro inicial")
        for r in AuditoriaRegistro.objects.select_related("producto", "usuario")
    ] + [
        Cambio(a.fecha_ajuste, a.producto, a.usuario, a.cantidad_ajustada, False, a.id, a.motivo)
        for a in AuditoriaEdicion.objects
                 .exclude(Q(cantidad_ajustada=0) & ~Q(motivo=AuditoriaEdicion.MOTIVO_ELIMINACION))
                 .select_related("producto", "usuario")
    ]
    # Mismo instante: el registro inicial va antes que cualquier ajuste
    cambios.sort(key=lambda c: (c.fecha, not c.es_registro, c.id), reverse=True)

    stock = {}  # id de producto -> stock antes del último cambio recorrido
    for c in cambios:
        if c.es_registro:
            c.stock_antes, c.stock_despues = 0, c.variacion
            if c.producto:
                stock[c.producto.id] = 0
        elif c.producto:  # producto eliminado: no hay stock desde el que reconstruir
            c.stock_despues = stock.get(c.producto.id, c.producto.stock_actual)
            c.stock_antes = c.stock_despues - c.variacion
            stock[c.producto.id] = c.stock_antes
    return cambios


def filtrar_cambios(cambios, desde=None, hasta=None, tipo="", producto=None, usuario=None):
    """
    Filtra el historial ya reconstruido (así el stock antes y después de cada fila
    sigue siendo el real aunque se muestre solo una parte).
    tipo: "entradas" (suman stock, incluido el registro inicial) o "salidas" (restan).
    """
    def pasa(c):
        if desde and c.fecha_local < desde:
            return False
        if hasta and c.fecha_local > hasta:
            return False
        if tipo == "entradas" and c.variacion <= 0:
            return False
        if tipo == "salidas" and c.variacion >= 0:
            return False
        if producto and (c.producto is None or c.producto.id != producto.id):
            return False
        if usuario and (c.usuario is None or c.usuario.id != usuario.id):
            return False
        return True

    return [c for c in cambios if pasa(c)]
