"""
Pone al día una base creada con una versión anterior del sistema:
  * fecha_ajuste y fecha_registro pasan de DATE a DATETIME sin perder datos.
  * Productos recibe las columnas fecha_elaboracion y fecha_compra
    (en MySQL, con el índice y la restricción de db/migracion_fechas_producto.sql).
  * Productos recibe eliminado_en (borrado lógico) y, en MySQL, las auditorías pasan
    a ON DELETE RESTRICT (db/migracion_borrado_logico.sql).
Sirve para MySQL y para la base de ejemplo en SQLite. Se puede ejecutar varias veces.
"""

from django.core.management.base import BaseCommand
from django.db import connection, models

from inventario.models import AuditoriaEdicion, AuditoriaRegistro, Producto

COLUMNAS = [(AuditoriaEdicion, "fecha_ajuste"), (AuditoriaRegistro, "fecha_registro")]


COLUMNAS_NUEVAS = [(Producto, "fecha_elaboracion"), (Producto, "fecha_compra"), (Producto, "eliminado_en")]

SQL_FECHAS_MYSQL = """
ALTER TABLE `Productos`
  ADD COLUMN `fecha_elaboracion` DATE NULL AFTER `fecha_vencimiento`,
  ADD COLUMN `fecha_compra` DATE NULL AFTER `fecha_elaboracion`,
  ADD INDEX `idx_productos_compra` (`fecha_compra`),
  ADD CONSTRAINT `chk_productos_fechas` CHECK (
    (`fecha_elaboracion` IS NULL OR `fecha_elaboracion` < `fecha_vencimiento`)
    AND (`fecha_elaboracion` IS NULL OR `fecha_compra` IS NULL OR `fecha_elaboracion` <= `fecha_compra`))
"""


SQL_BORRADO_MYSQL = [
    "ALTER TABLE `Productos` ADD COLUMN `eliminado_en` DATETIME(6) NULL AFTER `fecha_compra`, "
    "ADD INDEX `idx_productos_eliminado` (`eliminado_en`)",
]

# Claves foráneas de las auditorías hacia Productos: de SET NULL a RESTRICT
FK_PRODUCTO = [("Auditoria_edicion", "fk_Auditoria_Productos1"),
               ("Auditoria_registro", "fk_Auditoria_registro_Productos1")]


def columnas(tabla):
    with connection.cursor() as cursor:
        return {c.name for c in connection.introspection.get_table_description(cursor, tabla)}


def agregar_columnas_faltantes(salida=None):
    """Agrega las columnas nuevas de Productos que falten. Devuelve True si cambió algo."""
    tabla = Producto._meta.db_table
    existentes = columnas(tabla)
    faltantes = [n for _, n in COLUMNAS_NUEVAS if n not in existentes]
    if not faltantes:
        return False
    if connection.vendor == "mysql":
        with connection.cursor() as cursor:
            if "fecha_compra" in faltantes and "fecha_elaboracion" in faltantes:
                cursor.execute(SQL_FECHAS_MYSQL)
            elif "fecha_compra" in faltantes or "fecha_elaboracion" in faltantes:
                raise RuntimeError("Productos tiene solo una de las fechas nuevas: revisa la tabla a mano.")
            if "eliminado_en" in faltantes:
                for sql in SQL_BORRADO_MYSQL:
                    cursor.execute(sql)
    else:
        with connection.schema_editor() as editor:
            for nombre in faltantes:
                editor.add_field(Producto, Producto._meta.get_field(nombre))
    if salida:
        salida.write(f"  {tabla}: columnas agregadas ({', '.join(faltantes)}).")
    return True


def proteger_auditoria(salida=None):
    """MySQL: ON DELETE RESTRICT en las auditorías, para que nadie borre un producto con historial."""
    if connection.vendor != "mysql":
        return False
    cambios = False
    with connection.cursor() as cursor:
        for tabla, nombre in FK_PRODUCTO:
            cursor.execute(
                "SELECT DELETE_RULE FROM information_schema.REFERENTIAL_CONSTRAINTS "
                "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = %s AND CONSTRAINT_NAME = %s",
                [tabla, nombre])
            fila = cursor.fetchone()
            if fila is None:
                if salida:
                    salida.write(f"  {tabla}: no encontré la clave {nombre}; aplica db/migracion_borrado_logico.sql a mano.")
                continue
            if fila[0] == "RESTRICT":
                continue
            cursor.execute(f"ALTER TABLE `{tabla}` DROP FOREIGN KEY `{nombre}`")
            cursor.execute(
                f"ALTER TABLE `{tabla}` ADD CONSTRAINT `{nombre}` FOREIGN KEY (`Productos_idProductos`) "
                "REFERENCES `Productos` (`idProductos`) ON DELETE RESTRICT ON UPDATE NO ACTION")
            cambios = True
            if salida:
                salida.write(f"  {tabla}: un producto con historial ya no se puede borrar de la base (RESTRICT).")
    return cambios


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
            self.stdout.write("  Productos: ya tiene las fechas de compra y elaboración y el borrado lógico.")
        if proteger_auditoria(self.stdout):
            cambios += 1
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
