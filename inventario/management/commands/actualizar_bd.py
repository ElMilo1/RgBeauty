"""
Pone al día una base creada antes de guardar la hora en la auditoría:
fecha_ajuste y fecha_registro pasan de DATE a DATETIME sin perder datos.
Sirve para MySQL y para la base de ejemplo en SQLite. Se puede ejecutar varias veces.
"""

from django.core.management.base import BaseCommand
from django.db import connection, models

from inventario.models import AuditoriaEdicion, AuditoriaRegistro

COLUMNAS = [(AuditoriaEdicion, "fecha_ajuste"), (AuditoriaRegistro, "fecha_registro")]


def tipo_columna(tabla, columna):
    with connection.cursor() as cursor:
        for c in connection.introspection.get_table_description(cursor, tabla):
            if c.name == columna:
                return connection.introspection.get_field_type(c.type_code, c)
    return None


class Command(BaseCommand):
    help = "Convierte las fechas de auditoría a fecha con hora (DATE -> DATETIME)."

    def handle(self, *args, **opts):
        cambios = 0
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
