"""
Pone al día una base creada con una versión anterior del sistema:
  * fecha_ajuste y fecha_registro pasan de DATE a DATETIME sin perder datos.
  * Productos recibe las columnas fecha_elaboracion y fecha_compra
    (en MySQL, con el índice y la restricción de db/migracion_fechas_producto.sql).
Sirve para MySQL y para la base de ejemplo en SQLite. Se puede ejecutar varias veces.
"""

from django.core.management.base import BaseCommand
from django.db import connection, models

from inventario.models import AuditoriaEdicion, AuditoriaRegistro, Producto

COLUMNAS = [(AuditoriaEdicion, "fecha_ajuste"), (AuditoriaRegistro, "fecha_registro")]


COLUMNAS_NUEVAS = [(Producto, "fecha_elaboracion"), (Producto, "fecha_compra")]

SQL_FECHAS_MYSQL = """
ALTER TABLE `Productos`
  ADD COLUMN `fecha_elaboracion` DATE NULL AFTER `fecha_vencimiento`,
  ADD COLUMN `fecha_compra` DATE NULL AFTER `fecha_elaboracion`,
  ADD INDEX `idx_productos_compra` (`fecha_compra`),
  ADD CONSTRAINT `chk_productos_fechas` CHECK (
    (`fecha_elaboracion` IS NULL OR `fecha_elaboracion` < `fecha_vencimiento`)
    AND (`fecha_elaboracion` IS NULL OR `fecha_compra` IS NULL OR `fecha_elaboracion` <= `fecha_compra`))
"""


def columnas(tabla):
    with connection.cursor() as cursor:
        return {c.name for c in connection.introspection.get_table_description(cursor, tabla)}


def agregar_columnas_faltantes(salida=None):
    """Agrega fecha_elaboracion y fecha_compra si la tabla Productos no las tiene."""
    tabla = Producto._meta.db_table
    existentes = columnas(tabla)
    faltantes = [n for _, n in COLUMNAS_NUEVAS if n not in existentes]
    if not faltantes:
        return False
    if connection.vendor == "mysql" and len(faltantes) == 2:
        with connection.cursor() as cursor:
            cursor.execute(SQL_FECHAS_MYSQL)
    else:
        with connection.schema_editor() as editor:
            for nombre in faltantes:
                editor.add_field(Producto, Producto._meta.get_field(nombre))
    if salida:
        salida.write(f"  {tabla}: columnas agregadas ({', '.join(faltantes)}).")
    return True


def tipo_columna(tabla, columna):
    with connection.cursor() as cursor:
        for c in connection.introspection.get_table_description(cursor, tabla):
            if c.name == columna:
                return connection.introspection.get_field_type(c.type_code, c)
    return None


class Command(BaseCommand):
    help = ("Pone al día una base anterior: fechas de auditoría con hora y "
            "fechas de compra y elaboración en Productos.")

    def handle(self, *args, **opts):
        cambios = 1 if agregar_columnas_faltantes(self.stdout) else 0
        if not cambios:
            self.stdout.write("  Productos: ya tiene fecha de compra y de elaboración.")
        for modelo, nombre in COLUMNAS:
            tabla = modelo._meta.db_table
            nuevo = modelo._meta.get_field(nombre)
            if tipo_columna(tabla, nuevo.column) != "DateField":
                self.stdout.write(f"  {tabla}.{nuevo.column}: ya guarda la hora.")
                continue
            viejo = models.DateField()
            viejo.set_attributes_from_name(nombre)
            viejo.model = modelo
            with connection.schema_editor() as editor:
                editor.alter_field(modelo, viejo, nuevo)
            if connection.vendor == "sqlite":
                # SQLite conserva el texto "2026-10-13": se completa con la hora 00:00:00
                with connection.cursor() as cursor:
                    q = connection.ops.quote_name
                    cursor.execute(
                        f"UPDATE {q(tabla)} SET {q(nuevo.column)} = {q(nuevo.column)} || ' 00:00:00' "
                        f"WHERE length({q(nuevo.column)}) = 10"
                    )
            cambios += 1
            self.stdout.write(f"  {tabla}.{nuevo.column}: convertida a fecha con hora.")
        self.stdout.write(self.style.SUCCESS(
            "Base actualizada." if cambios else "No había nada que actualizar."))
