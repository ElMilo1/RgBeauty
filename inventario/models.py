"""
Modelos sobre las tablas que ya existen en MySQL ("Script sql.sql").

managed = False: Django NO crea ni modifica estas tablas; trabaja sobre el
esquema del equipo tal como está (mismos nombres de tabla y de columna).
"""

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


def hoy():
    return timezone.localdate()


class Usuario(models.Model):
    ROL_ADMIN = "Admin"
    ROL_EMPLEADO = "Empleado"
    ROLES = [(ROL_ADMIN, "Administrador"), (ROL_EMPLEADO, "Empleado")]

    id = models.AutoField(primary_key=True, db_column="idUsuarios")
    nombre = models.TextField()
    email = models.TextField()
    contrasena = models.TextField()  # hash bcrypt, igual que auth.py
    rol = models.TextField(choices=ROLES)

    class Meta:
        managed = False
        db_table = "Usuarios"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre

    @property
    def es_admin(self):
        return self.rol == self.ROL_ADMIN

    @property
    def iniciales(self):
        partes = [p for p in self.nombre.split() if p]
        return ("".join(p[0] for p in partes[:2]) or "?").upper()

    @property
    def rol_visible(self):
        return dict(self.ROLES).get(self.rol, self.rol)


class ProductoQuerySet(models.QuerySet):
    def vencidos(self):
        return self.filter(fecha_vencimiento__lt=hoy())

    def vigentes(self):
        return self.filter(fecha_vencimiento__gte=hoy())

    def stock_bajo(self):
        return self.vigentes().filter(stock_actual__lte=settings.RG_STOCK_CRITICO)

    def por_vencer(self):
        limite = hoy() + timedelta(days=settings.RG_DIAS_AVISO)
        return self.vigentes().filter(fecha_vencimiento__lte=limite)


class Producto(models.Model):
    id = models.AutoField(primary_key=True, db_column="idProductos")
    nombre = models.CharField(max_length=45)
    marca = models.CharField(max_length=45)
    descripcion = models.TextField()
    stock_actual = models.IntegerField()
    fecha_vencimiento = models.DateField()
    esta_bloqueado = models.BooleanField(default=False)
    # Trazabilidad (db/migracion_fechas_producto.sql). Quedan en NULL en los productos
    # registrados antes de agregarlas; la fecha de elaboración es opcional.
    fecha_elaboracion = models.DateField(null=True, blank=True)
    fecha_compra = models.DateField(null=True, blank=True)

    objects = ProductoQuerySet.as_manager()

    class Meta:
        managed = False
        db_table = "Productos"
        ordering = ["id"]

    def __str__(self):
        return f"{self.nombre} · {self.marca}"

    # --- Estado calculado (misma regla que crud.py) -------------------------
    @property
    def codigo(self):
        return f"RG-{self.id:03d}"

    @property
    def vencido(self):
        """Bloqueado únicamente si la fecha actual sobrepasa la de vencimiento."""
        return self.fecha_vencimiento < hoy()

    @property
    def dias_para_vencer(self):
        return (self.fecha_vencimiento - hoy()).days

    @property
    def por_vencer(self):
        return not self.vencido and self.dias_para_vencer <= settings.RG_DIAS_AVISO

    @property
    def stock_bajo(self):
        return not self.vencido and self.stock_actual <= settings.RG_STOCK_CRITICO

    @property
    def estado(self):
        if self.vencido:
            return "vencido"
        if self.stock_bajo:
            return "stock_bajo"
        return "disponible"


class AuditoriaRegistro(models.Model):
    id = models.AutoField(primary_key=True, db_column="idAuditoria_registro")
    cantidad_registrada = models.IntegerField()
    fecha_registro = models.DateTimeField()
    observacion = models.TextField(null=True, blank=True)
    usuario = models.ForeignKey(
        Usuario, models.DO_NOTHING, null=True, db_column="Usuarios_idUsuarios",
        related_name="registros",
    )
    producto = models.ForeignKey(
        Producto, models.SET_NULL, null=True, db_column="Productos_idProductos",
        related_name="registros",
    )

    class Meta:
        managed = False
        db_table = "Auditoria_registro"
        ordering = ["-id"]


class AuditoriaEdicion(models.Model):
    MOTIVOS = ["Compra", "Pérdida", "Uso interno"]

    id = models.AutoField(primary_key=True, db_column="idAuditoria")
    # Variación de stock del movimiento (+2, -1...). 0 = edición de datos.
    cantidad_ajustada = models.IntegerField()
    fecha_ajuste = models.DateTimeField()
    motivo = models.TextField()
    producto = models.ForeignKey(
        Producto, models.SET_NULL, null=True, db_column="Productos_idProductos",
        related_name="ediciones",
    )
    usuario = models.ForeignKey(
        Usuario, models.DO_NOTHING, null=True, db_column="Usuarios_idUsuarios",
        related_name="ediciones",
    )

    class Meta:
        managed = False
        db_table = "Auditoria_edicion"
        ordering = ["-id"]
