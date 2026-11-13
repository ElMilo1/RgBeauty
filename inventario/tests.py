from datetime import timedelta
from io import StringIO

from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from . import servicios
from .models import AuditoriaEdicion, AuditoriaRegistro, Producto, Usuario, hoy


class BaseRG(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = servicios.agregar_usuario("Ana López", "ana@rgbeauty.com", "clave12345", "Admin")
        cls.empleado = servicios.agregar_usuario("Camila Rojas", "camila@rgbeauty.com", "clave12345", "Empleado")
        cls.vigente = servicios.agregar_producto("Sérum", "Lumière", "Desc", 4, hoy() + timedelta(days=11), cls.admin)
        cls.vencido = servicios.agregar_producto("Tónico", "Botánica", "Desc", 8, hoy() - timedelta(days=3), cls.admin)

    def entrar(self, email="ana@rgbeauty.com"):
        r = self.client.post(reverse("inventario:acceso"), {"email": email, "password": "clave12345"})
        self.assertRedirects(r, reverse("inventario:resumen"))


class AccesoTests(BaseRG):
    def test_requiere_sesion(self):
        r = self.client.get(reverse("inventario:catalogo"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/acceso/", r["Location"])

    def test_clave_incorrecta(self):
        r = self.client.post(reverse("inventario:acceso"), {"email": "ana@rgbeauty.com", "password": "mala"})
        self.assertContains(r, "no coinciden")

    def test_entrar_y_salir(self):
        self.entrar()
        self.assertContains(self.client.get(reverse("inventario:resumen")), "Resumen del inventario")
        self.client.post(reverse("inventario:salir"))
        self.assertEqual(self.client.get(reverse("inventario:resumen")).status_code, 302)


class ReglasTests(BaseRG):
    def test_registro_bloquea_vencidos_y_audita(self):
        self.assertTrue(self.vencido.esta_bloqueado)
        self.assertFalse(self.vigente.esta_bloqueado)
        self.assertEqual(AuditoriaRegistro.objects.filter(producto=self.vigente).get().cantidad_registrada, 4)

    def test_ajuste_suma_resta_y_audita(self):
        servicios.ajustar_stock(self.vigente.id, 3, "Compra", self.admin)
        servicios.ajustar_stock(self.vigente.id, -2, "Uso interno", self.admin)
        p = Producto.objects.get(id=self.vigente.id)
        self.assertEqual(p.stock_actual, 5)
        movs = servicios.movimientos_de(p)
        self.assertEqual([(m.stock_antes, m.stock_despues) for m in movs], [(7, 5), (4, 7)])

    def test_no_ajusta_vencidos_ni_negativos(self):
        with self.assertRaises(servicios.AjusteNoPermitido):
            servicios.ajustar_stock(self.vencido.id, 1, "Compra", self.admin)
        with self.assertRaises(servicios.AjusteNoPermitido):
            servicios.ajustar_stock(self.vigente.id, -10, "Pérdida", self.admin)


class AuditoriaTests(BaseRG):
    def test_historial_con_stock_antes_y_despues(self):
        servicios.ajustar_stock(self.vigente.id, 3, "Compra", self.empleado)
        servicios.ajustar_stock(self.vigente.id, -2, "Uso interno", self.admin)
        filas = [(c.producto.nombre, c.stock_antes, c.stock_despues, c.usuario.nombre)
                 for c in servicios.historial_auditoria() if c.producto == self.vigente]
        self.assertEqual(filas, [
            ("Sérum", 7, 5, "Ana López"),
            ("Sérum", 4, 7, "Camila Rojas"),
            ("Sérum", 0, 4, "Ana López"),
        ])

    def test_pantalla_muestra_hora_y_producto_eliminado(self):
        servicios.ajustar_stock(self.vigente.id, 1, "Compra", self.admin)
        servicios.eliminar_producto(self.vencido)
        self.entrar("camila@rgbeauty.com")
        r = self.client.get(reverse("inventario:auditoria"))
        self.assertContains(r, "Stock post cambio")
        self.assertContains(r, "Producto eliminado")
        self.assertContains(r, timezone.localtime().strftime("%H:"))


class PantallasTests(BaseRG):
    def test_todas_las_pantallas_cargan(self):
        self.entrar()
        for nombre in ["resumen", "catalogo", "registrar", "ajuste", "auditoria", "usuarios"]:
            self.assertEqual(self.client.get(reverse(f"inventario:{nombre}")).status_code, 200, nombre)
        self.assertEqual(self.client.get(reverse("inventario:editar", args=[self.vigente.id])).status_code, 200)

    def test_filtros_catalogo(self):
        servicios.agregar_producto("Aceite", "Essenza", "Desc", 20, hoy() + timedelta(days=200), self.admin)
        self.entrar()
        self.assertContains(self.client.get(reverse("inventario:catalogo")), "Disponible")
        r = self.client.get(reverse("inventario:catalogo"), {"estado": "vencidos"})
        self.assertContains(r, "Tónico")
        self.assertNotContains(r, "Sérum")
        r = self.client.get(reverse("inventario:catalogo"), {"q": "RG-001"})
        self.assertContains(r, "Sérum")

    def test_registrar_sin_fecha_muestra_error(self):
        self.entrar()
        r = self.client.post(reverse("inventario:registrar"),
                             {"nombre": "Crema", "marca": "Essenza", "descripcion": "x", "stock": 10})
        self.assertContains(r, "No se pudo registrar el producto")
        self.assertContains(r, "La Fecha de Vencimiento es obligatoria")
        self.assertContains(r, "Falta la Fecha de Vencimiento")

    def test_ajuste_por_formulario(self):
        self.entrar()
        r = self.client.post(reverse("inventario:ajuste"), {
            "producto": self.vigente.id, "tipo": "restar", "cantidad": 1, "motivo": "Uso interno"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Producto.objects.get(id=self.vigente.id).stock_actual, 3)
        self.assertEqual(AuditoriaEdicion.objects.get().cantidad_ajustada, -1)

    def test_empleado_no_elimina_ni_ve_usuarios(self):
        self.entrar("camila@rgbeauty.com")
        self.client.post(reverse("inventario:eliminar", args=[self.vigente.id]))
        self.assertTrue(Producto.objects.filter(id=self.vigente.id).exists())
        self.assertEqual(self.client.get(reverse("inventario:usuarios")).status_code, 302)

    def test_admin_elimina_y_conserva_auditoria(self):
        self.entrar()
        self.client.post(reverse("inventario:eliminar", args=[self.vencido.id]))
        self.assertFalse(Producto.objects.filter(id=self.vencido.id).exists())
        self.assertEqual(AuditoriaRegistro.objects.filter(producto__isnull=True).count(), 1)

    def test_crear_usuario(self):
        self.entrar()
        self.client.post(reverse("inventario:usuarios"), {
            "nombre": "Nueva", "email": "nueva@rgbeauty.com", "password": "segura123", "rol": "Empleado"})
        u = Usuario.objects.get(email="nueva@rgbeauty.com")
        self.assertTrue(u.contrasena.startswith("$2"))


class ActualizarBDTests(TransactionTestCase):
    """Una base creada antes (fechas de auditoría DATE) se convierte sin perder datos."""

    def test_convierte_fechas_a_fecha_con_hora(self):
        from django.core.management import call_command
        from django.db import connection, models

        from .management.commands.actualizar_bd import COLUMNAS, tipo_columna

        # Simula el esquema anterior: columnas DATE
        for modelo, nombre in COLUMNAS:
            nuevo = modelo._meta.get_field(nombre)
            viejo = models.DateField()
            viejo.set_attributes_from_name(nombre)
            viejo.model = modelo
            with connection.schema_editor() as editor:
                editor.alter_field(modelo, nuevo, viejo)
            self.assertEqual(tipo_columna(modelo._meta.db_table, nuevo.column), "DateField")
        with connection.cursor() as cursor:
            cursor.execute(
                'INSERT INTO "Auditoria_edicion" (cantidad_ajustada, fecha_ajuste, motivo) '
                "VALUES (2, '2026-10-13', 'Compra')"
            )

        call_command("actualizar_bd", stdout=StringIO())
        call_command("actualizar_bd", stdout=StringIO())  # repetirlo no falla

        for modelo, nombre in COLUMNAS:
            columna = modelo._meta.get_field(nombre).column
            self.assertEqual(tipo_columna(modelo._meta.db_table, columna), "DateTimeField")
        fecha = timezone.localtime(AuditoriaEdicion.objects.get().fecha_ajuste)
        self.assertEqual((fecha.date().isoformat(), fecha.hour, fecha.minute), ("2026-10-13", 0, 0))
        self.assertEqual(servicios.historial_auditoria()[0].variacion, 2)
