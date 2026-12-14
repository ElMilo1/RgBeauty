import os
import secrets
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from inventario.models import (
    AuditoriaEdicion, AuditoriaRegistro, Producto, Usuario, hoy,
)
from inventario.management.commands.actualizar_bd import agregar_columnas_faltantes
from inventario.sesion import hashear_contrasena

MODELOS = [Usuario, Producto, AuditoriaEdicion, AuditoriaRegistro]

# nombre, marca, stock, días hasta el vencimiento (negativo = vencido)
PRODUCTOS = [
    ("Sérum vitamina C", "Lumière", 4, 11, "Sérum antioxidante con vitamina C al 15%."),
    ("Crema hidratante", "Dermavita", 12, 18, "Crema facial de uso diario para piel seca."),
    ("Protector solar FPS 50", "Dermavita", 18, 245, "Protector de amplio espectro, textura ligera."),
    ("Gel limpiador", "Lumière", 3, 154, "Gel limpiador suave para todo tipo de piel."),
    ("Mascarilla de arcilla", "Botánica", 6, -8, "Mascarilla purificante de arcilla verde."),
    ("Tónico facial", "Botánica", 8, -28, "Tónico equilibrante con agua de rosas."),
    ("Aceite de masaje", "Essenza", 10, 307, "Aceite corporal de almendras para masajes."),
    ("Agua micelar", "Dermavita", 16, 95, "Desmaquillante micelar sin enjuague."),
]


class Command(BaseCommand):
    help = (
        "Carga datos de ejemplo (8 productos y 2 usuarios). "
        "Si las tablas no existen (SQLite de prueba) las crea con el mismo esquema."
    )

    def add_arguments(self, parser):
        parser.add_argument("--forzar", action="store_true",
                            help="Borra los datos existentes y reinicia los IDs antes de cargar.")
        parser.add_argument("--clave",
                            help="Contraseña de los usuarios de prueba. Si no se indica, se usa RG_DEMO_CLAVE "
                                 "o se genera una al azar (se muestra solo en esta consola).")

    def handle(self, *args, **opts):
        existentes = set(connection.introspection.table_names())
        faltantes = [m for m in MODELOS if m._meta.db_table not in existentes]
        if faltantes:
            with connection.schema_editor() as editor:
                for modelo in faltantes:
                    editor.create_model(modelo)
                    self.stdout.write(f"  Tabla creada: {modelo._meta.db_table}")
        # Una base de ejemplo creada con una versión anterior no tiene las fechas nuevas
        agregar_columnas_faltantes(self.stdout)

        if Producto.objects.exists() or Usuario.objects.exists():
            if not opts["forzar"]:
                raise CommandError("Ya hay datos. Usa --forzar para reemplazarlos.")
            AuditoriaEdicion.objects.all().delete()
            AuditoriaRegistro.objects.all().delete()
            Producto.objects.all().delete()
            Usuario.objects.all().delete()
            self._reiniciar_ids()

        clave = opts["clave"] or os.environ.get("RG_DEMO_CLAVE") or secrets.token_urlsafe(9)

        with transaction.atomic():
            ana = Usuario.objects.create(
                nombre="Ana López", email="ana@rgbeauty.com",
                contrasena=hashear_contrasena(clave), rol=Usuario.ROL_ADMIN)
            Usuario.objects.create(
                nombre="Camila Rojas", email="camila@rgbeauty.com",
                contrasena=hashear_contrasena(clave), rol=Usuario.ROL_EMPLEADO)

            d = hoy()
            ahora = timezone.now()
            for nombre, marca, stock, dias, desc in PRODUCTOS:
                inicial = 0 if nombre == "Sérum vitamina C" else stock
                compra = d - timedelta(days=30)
                p = Producto.objects.create(
                    nombre=nombre, marca=marca, descripcion=desc, stock_actual=inicial,
                    fecha_vencimiento=d + timedelta(days=dias), esta_bloqueado=dias < 0,
                    fecha_compra=compra,
                    # El agua micelar queda sin fecha de elaboración: es un dato opcional
                    fecha_elaboracion=None if nombre == "Agua micelar" else compra - timedelta(days=75))
                AuditoriaRegistro.objects.create(
                    cantidad_registrada=inicial, fecha_registro=ahora - timedelta(days=30),
                    observacion="Registro inicial", usuario=ana, producto=p)
                if nombre == "Sérum vitamina C":
                    for hace, delta, motivo in [(2, 3, "Compra"), (1, -1, "Uso interno"), (0, 2, "Compra")]:
                        AuditoriaEdicion.objects.create(
                            cantidad_ajustada=delta, fecha_ajuste=ahora - timedelta(days=hace, hours=hace),
                            motivo=motivo, producto=p, usuario=ana)
                    p.stock_actual = stock
                    p.save(update_fields=["stock_actual"])

        self.stdout.write(self.style.SUCCESS(
            "Datos de ejemplo listos. Usuarios: ana@rgbeauty.com (Admin) y camila@rgbeauty.com (Empleado)."))
        if not (opts["clave"] or os.environ.get("RG_DEMO_CLAVE")):
            self.stdout.write(f"Contraseña de prueba generada para esta carga: {clave}")
            self.stdout.write("Anótala ahora: no se guarda en ningún archivo.")

    def _reiniciar_ids(self):
        """Que los IDs vuelvan a partir en 1 (RG-001) después de --forzar."""
        tablas = [m._meta.db_table for m in MODELOS]
        with connection.cursor() as cur:
            if connection.vendor == "mysql":
                for t in tablas:
                    cur.execute(f"ALTER TABLE `{t}` AUTO_INCREMENT = 1")
            elif connection.vendor == "sqlite":
                cur.execute("SELECT name FROM sqlite_master WHERE name = 'sqlite_sequence'")
                if cur.fetchone():
                    marcas = ", ".join(["%s"] * len(tablas))
                    cur.execute(f"DELETE FROM sqlite_sequence WHERE name IN ({marcas})", tablas)
