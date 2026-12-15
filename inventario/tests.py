from datetime import timedelta
from io import BytesIO, StringIO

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
        servicios.eliminar_producto(self.vencido, self.admin)
        self.entrar("camila@rgbeauty.com")
        r = self.client.get(reverse("inventario:auditoria"))
        self.assertContains(r, "Stock post cambio")
        # El producto eliminado sigue identificado en su historial
        self.assertContains(r, self.vencido.nombre)
        self.assertContains(r, "Eliminado el")
        self.assertNotContains(r, "Producto eliminado")
        self.assertContains(r, timezone.localtime().strftime("%H:"))


class PantallasTests(BaseRG):
    def test_todas_las_pantallas_cargan(self):
        self.entrar()
        for nombre in ["resumen", "catalogo", "registrar", "ajuste", "auditoria", "usuarios"]:
            self.assertEqual(self.client.get(reverse(f"inventario:{nombre}")).status_code, 200, nombre)
        self.assertEqual(self.client.get(reverse("inventario:editar", args=[self.vigente.id])).status_code, 200)

    def test_identidad_de_marca(self):
        """Logo, favicon y tipografías de RG Beauty Spa en el acceso y dentro de la app."""
        from django.contrib.staticfiles import finders

        acceso = self.client.get(reverse("inventario:acceso"))
        self.assertContains(acceso, "img/marca/logo-vertical-rosa.svg")
        self.assertContains(acceso, "favicon.ico")
        self.assertContains(acceso, "css/fuentes.css")
        self.assertNotContains(acceso, "fonts.googleapis.com")
        self.entrar()
        self.assertContains(self.client.get(reverse("inventario:resumen")), "img/marca/logo-horizontal-rosa.svg")
        for ruta in ["favicon.ico", "img/marca/logo-vertical-rosa.svg", "img/marca/logo-horizontal-rosa.svg",
                     "img/marca/diamante-rosa.svg", "img/marca/apple-touch-icon.png",
                     "fuentes/poppins-latin-400-normal.woff2", "fuentes/cormorant-garamond-latin-500-normal.woff2"]:
            self.assertIsNotNone(finders.find(ruta), ruta)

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
                             {"nombre": "Crema", "marca": "Essenza", "descripcion": "x", "stock": 10,
                              "fecha_compra": hoy().isoformat()})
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
        stock = self.vencido.stock_actual
        self.client.post(reverse("inventario:eliminar", args=[self.vencido.id]))
        # Sale del inventario (catálogo, resumen, ajuste)...
        self.assertFalse(Producto.objects.filter(id=self.vencido.id).exists())
        self.assertNotContains(self.client.get(reverse("inventario:catalogo")), self.vencido.codigo)
        # ...pero la fila y todo su historial siguen ligados al producto
        p = Producto.todos.get(id=self.vencido.id)
        self.assertIsNotNone(p.eliminado_en)
        self.assertEqual(AuditoriaRegistro.objects.filter(producto=p).count(), 1)
        self.assertFalse(AuditoriaRegistro.objects.filter(producto__isnull=True).exists())
        baja = AuditoriaEdicion.objects.get(producto=p)
        self.assertEqual((baja.cantidad_ajustada, baja.motivo, baja.usuario.email),
                         (-stock, "Eliminación del producto", "ana@rgbeauty.com"))
        # Un producto eliminado ya no se puede editar ni ajustar
        self.assertEqual(self.client.get(reverse("inventario:editar", args=[p.id])).status_code, 404)

    def test_la_base_no_deja_borrar_un_producto_con_historial(self):
        from django.db.models import ProtectedError
        with self.assertRaises(ProtectedError):
            Producto.objects.get(id=self.vencido.id).delete()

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


# --------------------------------------------------------------------- Firebase
class _Ref:
    def __init__(self, db, col, ident):
        self.db, self.col, self.id = db, col, ident

    def set(self, doc, timeout=None, en_lote=False):
        if not en_lote:
            self.db.timeouts.append(timeout)
        self.db.datos.setdefault(self.col, {})[self.id] = dict(doc)

    def update(self, cambios):
        self.db.datos[self.col][self.id].update(cambios)

    def delete(self):
        self.db.datos.get(self.col, {}).pop(self.id, None)


class _Snap:
    def __init__(self, ref):
        self.reference = ref


class _Col:
    def __init__(self, db, nombre, filtro=None):
        self.db, self.nombre, self.filtro = db, nombre, filtro

    def document(self, ident):
        return _Ref(self.db, self.nombre, ident)

    def where(self, campo, op, valor):
        return _Col(self.db, self.nombre, (campo, valor))

    def stream(self, timeout=None):
        self.db.timeouts.append(timeout)
        for ident, doc in list(self.db.datos.get(self.nombre, {}).items()):
            if self.filtro is None or doc.get(self.filtro[0]) == self.filtro[1]:
                yield _Snap(_Ref(self.db, self.nombre, ident))

    def list_documents(self):
        return [_Ref(self.db, self.nombre, i) for i in list(self.db.datos.get(self.nombre, {}))]

    def count(self):
        n = len(self.db.datos.get(self.nombre, {}))

        class _Agg:
            def get(self_inner):
                return [[type("V", (), {"value": n})()]]
        return _Agg()


class _Lote:
    def set(self, ref, doc):
        self.ops.append(lambda: ref.set(doc, en_lote=True))

    def update(self, ref, cambios):
        self.ops.append(lambda: ref.update(cambios))

    def delete(self, ref):
        self.ops.append(ref.delete)

    def __init__(self, db=None):
        self.ops, self.db = [], db

    def commit(self, timeout=None):
        if self.db is not None:
            self.db.timeouts.append(timeout)
        for op in self.ops:
            op()


class FirestoreFalso:
    """Firestore en memoria con las operaciones que usa nube.py."""
    def __init__(self, fallar=False):
        self.datos, self.fallar, self.timeouts = {}, fallar, []

    def collection(self, nombre):
        if self.fallar:
            raise ConnectionError("sin conexión")
        return _Col(self, nombre)

    def batch(self):
        if self.fallar:
            raise ConnectionError("sin conexión")
        return _Lote(self)


from django.test import override_settings  # noqa: E402
from unittest import mock  # noqa: E402

from . import nube  # noqa: E402


@override_settings(RG_FIREBASE=True)
class FirebaseTests(BaseRG):
    def setUp(self):
        self.db = FirestoreFalso()
        parche = mock.patch.object(nube, "cliente", return_value=self.db)
        parche.start()
        self.addCleanup(parche.stop)

    def test_registro_copia_producto_y_auditoria_tras_el_commit(self):
        with self.captureOnCommitCallbacks(execute=True):
            p = servicios.agregar_producto("Gel", "Lumière", "Desc", 7, hoy() + timedelta(days=90), self.admin)
        doc = self.db.datos["productos"][str(p.id)]
        self.assertEqual((doc["codigo"], doc["stock_actual"], doc["esta_bloqueado"]), (p.codigo, 7, False))
        reg = next(d for d in self.db.datos["auditoria_registro"].values() if d["producto_id"] == p.id)
        self.assertEqual((reg["cantidad_registrada"], reg["usuario_nombre"]), (7, "Ana López"))
        self.assertIsNotNone(reg["fecha_registro"].tzinfo)

    def test_ajuste_copia_variacion_y_stock(self):
        with self.captureOnCommitCallbacks(execute=True):
            servicios.ajustar_stock(self.vigente.id, -1, "Uso interno", self.admin)
        self.assertEqual(self.db.datos["productos"][str(self.vigente.id)]["stock_actual"], 3)
        (mov,) = self.db.datos["auditoria_edicion"].values()
        self.assertEqual((mov["cantidad_ajustada"], mov["motivo"], mov["producto_codigo"]),
                         (-1, "Uso interno", self.vigente.codigo))

    def test_escrituras_con_tiempo_maximo(self):
        """Ninguna escritura en Firestore puede dejar colgada la pantalla."""
        with self.captureOnCommitCallbacks(execute=True):
            servicios.ajustar_stock(self.vigente.id, 1, "Compra", self.admin)
        with self.captureOnCommitCallbacks(execute=True):
            servicios.agregar_usuario("Otra", "otra@rgbeauty.com", "clave12345", "Empleado")
        with self.captureOnCommitCallbacks(execute=True):
            servicios.eliminar_producto(Producto.objects.get(pk=self.vigente.id), self.admin)
        self.assertTrue(self.db.timeouts)
        self.assertEqual(set(self.db.timeouts), {nube.TIEMPO_MAX})

    def test_usuario_sin_contrasena(self):
        with self.captureOnCommitCallbacks(execute=True):
            u = servicios.agregar_usuario("Nueva", "nueva@rgbeauty.com", "clave12345", "Empleado")
        doc = self.db.datos["usuarios"][str(u.id)]
        self.assertNotIn("contrasena", doc)
        self.assertEqual(doc["rol"], "Empleado")

    def test_eliminar_marca_el_producto_y_copia_la_baja(self):
        with self.captureOnCommitCallbacks(execute=True):
            servicios.ajustar_stock(self.vigente.id, 2, "Compra", self.admin)
        with self.captureOnCommitCallbacks(execute=True):
            servicios.eliminar_producto(Producto.objects.get(id=self.vigente.id), self.admin)
        doc = self.db.datos["productos"][str(self.vigente.id)]
        self.assertIsNotNone(doc["eliminado_en"])
        self.assertEqual(doc["stock_actual"], 0)
        movs = sorted(self.db.datos["auditoria_edicion"].values(), key=lambda m: m["id"])
        self.assertEqual([m["motivo"] for m in movs], ["Compra", "Eliminación del producto"])
        self.assertTrue(all(m["producto_id"] == self.vigente.id for m in movs))

    def test_fallo_de_firestore_no_afecta_mysql(self):
        self.db.fallar = True
        with self.assertLogs("inventario.nube", "ERROR"):
            with self.captureOnCommitCallbacks(execute=True):
                servicios.ajustar_stock(self.vigente.id, 1, "Compra", self.admin)
        self.assertEqual(Producto.objects.get(id=self.vigente.id).stock_actual, 5)

    def test_sincronizar_y_verificar(self):
        from django.core.management import call_command

        self.db.datos["productos"] = {"999": {"id": 999}}  # documento huérfano
        salida = StringIO()
        call_command("sincronizar_firebase", "--purgar", stdout=salida)
        self.assertIn("misma cantidad", salida.getvalue())
        self.assertNotIn("999", self.db.datos["productos"])
        self.assertEqual(len(self.db.datos["auditoria_registro"]), AuditoriaRegistro.objects.count())

    @override_settings(RG_FIREBASE=False)
    def test_apagado_no_escribe(self):
        with self.captureOnCommitCallbacks(execute=True):
            servicios.ajustar_stock(self.vigente.id, 1, "Compra", self.admin)
        self.assertEqual(self.db.datos, {})


# --------------------------------------------------------------------- Seguridad y datos de prueba
from django.core.cache import cache  # noqa: E402


class LimiteIntentosTests(BaseRG):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_bloquea_tras_cinco_fallos_aunque_la_clave_sea_correcta(self):
        url = reverse("inventario:acceso")
        for _ in range(5):
            self.client.post(url, {"email": "ana@rgbeauty.com", "password": "mala"})
        r = self.client.post(url, {"email": "ana@rgbeauty.com", "password": "clave12345"})
        self.assertContains(r, "demasiados intentos fallidos")
        self.assertEqual(self.client.get(reverse("inventario:resumen")).status_code, 302)

    def test_acceso_correcto_reinicia_el_contador(self):
        url = reverse("inventario:acceso")
        for _ in range(4):
            self.client.post(url, {"email": "ana@rgbeauty.com", "password": "mala"})
        self.entrar()
        self.client.post(reverse("inventario:salir"))
        for _ in range(4):
            self.client.post(url, {"email": "ana@rgbeauty.com", "password": "mala"})
        self.entrar()

    def test_registro_marca_fecha_como_requerida(self):
        self.entrar()
        self.assertContains(self.client.get(reverse("inventario:registrar")), "Requerido")


class CargarDemoTests(TestCase):
    def test_forzar_reinicia_ids_y_usa_la_clave_indicada(self):
        from django.core.management import call_command

        call_command("cargar_demo", "--forzar", "--clave", "prueba-demo-1", stdout=StringIO())
        call_command("cargar_demo", "--forzar", "--clave", "prueba-demo-2", stdout=StringIO())
        self.assertEqual(Producto.objects.order_by("id").first().codigo, "RG-001")
        r = self.client.post(reverse("inventario:acceso"),
                             {"email": "ana@rgbeauty.com", "password": "prueba-demo-2"})
        self.assertRedirects(r, reverse("inventario:resumen"))

    def test_sin_clave_genera_una_al_azar(self):
        from django.core.management import call_command

        salida = StringIO()
        call_command("cargar_demo", "--forzar", stdout=salida)
        self.assertIn("Contraseña de prueba generada", salida.getvalue())
        self.assertNotIn("rgbeauty2026", salida.getvalue())


# --- Fechas de compra y de elaboración ----------------------------------------
class FechasProductoTests(TestCase):
    def setUp(self):
        self.admin = servicios.agregar_usuario("Ana", "ana@rgbeauty.com", "clave12345", "Admin")
        self.client.post(reverse("inventario:acceso"), {"email": "ana@rgbeauty.com", "password": "clave12345"})

    def datos(self, **cambios):
        d = {"nombre": "Crema de manos", "marca": "Essenza", "descripcion": "x", "stock": 10,
             "fecha_vencimiento": (hoy() + timedelta(days=300)).isoformat(),
             "fecha_compra": (hoy() - timedelta(days=2)).isoformat(),
             "fecha_elaboracion": (hoy() - timedelta(days=60)).isoformat()}
        d.update(cambios)
        return {k: v for k, v in d.items() if v is not None}

    def test_registro_guarda_compra_y_elaboracion(self):
        r = self.client.post(reverse("inventario:registrar"), self.datos())
        self.assertEqual(r.status_code, 302)
        p = Producto.objects.get()
        self.assertEqual(p.fecha_compra, hoy() - timedelta(days=2))
        self.assertEqual(p.fecha_elaboracion, hoy() - timedelta(days=60))
        self.assertContains(self.client.get(reverse("inventario:catalogo")), "Elab.")

    def test_compra_obligatoria_y_elaboracion_opcional(self):
        r = self.client.post(reverse("inventario:registrar"), self.datos(fecha_compra=None))
        self.assertContains(r, "La fecha de compra es obligatoria.")
        r = self.client.post(reverse("inventario:registrar"), self.datos(fecha_elaboracion=None))
        self.assertEqual(r.status_code, 302)
        self.assertIsNone(Producto.objects.get().fecha_elaboracion)

    def test_rechaza_fechas_fuera_de_orden(self):
        casos = [
            ({"fecha_compra": (hoy() + timedelta(days=1)).isoformat()},
             "La fecha de compra no puede ser posterior a hoy."),
            ({"fecha_elaboracion": (hoy() - timedelta(days=1)).isoformat()},
             "La fecha de elaboración no puede ser posterior a la de compra."),
            ({"fecha_vencimiento": (hoy() - timedelta(days=90)).isoformat()},
             "La fecha de elaboración debe ser anterior al vencimiento."),
        ]
        for cambios, mensaje in casos:
            with self.subTest(mensaje):
                r = self.client.post(reverse("inventario:registrar"), self.datos(**cambios))
                self.assertContains(r, mensaje)
        self.assertFalse(Producto.objects.exists())

    def test_edicion_completa_una_vez_y_despues_no_cambia(self):
        p = servicios.agregar_producto("Gel", "Lumière", "x", 5, hoy() + timedelta(days=90), self.admin)
        self.assertIsNone(p.fecha_compra)  # producto anterior a las fechas nuevas
        url = reverse("inventario:editar", args=[p.id])
        compra = hoy() - timedelta(days=10)
        self.client.post(url, {"nombre": "Gel", "marca": "Lumière", "descripcion": "x",
                               "fecha_compra": compra.isoformat()})
        self.assertEqual(Producto.objects.get(id=p.id).fecha_compra, compra)
        # Ya guardada: el campo queda deshabilitado y un POST con otra fecha no la cambia
        self.assertContains(self.client.get(url), "Ya registrada: no se puede cambiar.")
        self.client.post(url, {"nombre": "Gel", "marca": "Lumière", "descripcion": "x",
                               "fecha_compra": (hoy() - timedelta(days=1)).isoformat()})
        self.assertEqual(Producto.objects.get(id=p.id).fecha_compra, compra)

    def test_firestore_copia_las_fechas(self):
        p = servicios.agregar_producto("Gel", "Lumière", "x", 5, hoy() + timedelta(days=90), self.admin,
                                       fecha_compra=hoy(), fecha_elaboracion=None)
        doc = nube.doc_producto(p)
        self.assertEqual(doc["fecha_compra"], hoy().isoformat())
        self.assertIsNone(doc["fecha_elaboracion"])



class ActualizarFechasProductoTests(TransactionTestCase):
    """Una base anterior (sin fecha de compra ni de elaboración) recibe las columnas."""

    def test_actualizar_bd_agrega_las_columnas_que_faltan(self):
        from django.core.management import call_command
        from django.db import connection

        from .management.commands.actualizar_bd import columnas

        with connection.schema_editor() as editor:
            for nombre in ("fecha_compra", "fecha_elaboracion", "eliminado_en"):
                editor.remove_field(Producto, Producto._meta.get_field(nombre))
        self.assertNotIn("fecha_compra", columnas("Productos"))
        salida = StringIO()
        call_command("actualizar_bd", stdout=salida)
        call_command("actualizar_bd", stdout=StringIO())  # repetirlo no falla
        self.assertIn("columnas agregadas", salida.getvalue())
        self.assertTrue({"fecha_compra", "fecha_elaboracion", "eliminado_en"} <= columnas("Productos"))


# --- Auditoría: filtros, Excel y guía de salida -------------------------------
class ExportarAuditoriaTests(TestCase):
    def setUp(self):
        self.admin = servicios.agregar_usuario("Ana López", "ana@rgbeauty.com", "clave12345", "Admin")
        self.camila = servicios.agregar_usuario("Camila Rojas", "camila@rgbeauty.com", "clave12345", "Empleado")
        self.serum = servicios.agregar_producto("Sérum", "Lumière", "x", 10, hoy() + timedelta(days=90), self.admin,
                                                fecha_compra=hoy() - timedelta(days=5))
        self.gel = servicios.agregar_producto("Gel", "Essenza", "x", 8, hoy() + timedelta(days=90), self.admin)
        servicios.ajustar_stock(self.serum.id, -2, "Uso interno", self.camila)
        servicios.ajustar_stock(self.serum.id, -1, "Pérdida", self.admin)
        servicios.ajustar_stock(self.gel.id, 4, "Compra", self.admin)
        self.client.post(reverse("inventario:acceso"), {"email": "ana@rgbeauty.com", "password": "clave12345"})

    def test_filtros_por_tipo_producto_y_usuario(self):
        url = reverse("inventario:auditoria")
        r = self.client.get(url, {"tipo": "salidas"})
        self.assertEqual(r.context["pagina"].paginator.count, 2)
        r = self.client.get(url, {"producto": self.gel.id})
        self.assertEqual(r.context["pagina"].paginator.count, 2)  # registro inicial + compra
        r = self.client.get(url, {"usuario": self.camila.id})
        self.assertEqual([c.motivo for c in r.context["pagina"]], ["Uso interno"])
        r = self.client.get(url, {"desde": (hoy() + timedelta(days=1)).isoformat()})
        self.assertContains(r, "No hay movimientos con estos filtros.")

    def test_rango_de_fechas_invertido_muestra_error(self):
        r = self.client.get(reverse("inventario:auditoria"),
                            {"desde": hoy().isoformat(), "hasta": (hoy() - timedelta(days=3)).isoformat()})
        self.assertContains(r, "La fecha final debe ser igual o posterior a la inicial.")

    def test_excel_con_movimientos_y_trazabilidad(self):
        from openpyxl import load_workbook

        r = self.client.get(reverse("inventario:auditoria_excel"), {"producto": self.serum.id})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"],
                         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertIn('attachment; filename="auditoria_rgbeauty_', r["Content-Disposition"])
        libro = load_workbook(BytesIO(r.content))
        self.assertEqual(libro.sheetnames, ["Movimientos", "Productos"])
        mov = libro["Movimientos"]
        self.assertIn(f"producto Sérum ({self.serum.codigo})", mov["A3"].value)
        filas = list(mov.iter_rows(min_row=6, values_only=True))
        self.assertEqual(len(filas), 3)
        self.assertEqual([f[6] for f in filas], ["Pérdida", "Uso interno", "Registro inicial"])
        self.assertEqual([(f[8], f[9]) for f in filas], [(8, 7), (10, 8), (0, 10)])
        self.assertEqual(filas[0][12].date(), hoy() - timedelta(days=5))  # fecha de compra
        prod = list(libro["Productos"].iter_rows(min_row=6, values_only=True))
        self.assertEqual(prod[0][0], self.serum.codigo)
        self.assertEqual(prod[0][6:12], (5, 10, 2, 1, 0, 7))  # días, entradas, uso, pérdidas, bajas, stock

    def test_excel_muestra_productos_eliminados_y_sus_bajas(self):
        from openpyxl import load_workbook

        servicios.eliminar_producto(self.gel, self.admin)  # le quedaban 12 unidades
        libro = load_workbook(BytesIO(self.client.get(reverse("inventario:auditoria_excel")).content))
        gel = next(f for f in libro["Productos"].iter_rows(min_row=6, values_only=True) if f[1] == "Gel")
        self.assertEqual((gel[10], gel[11], gel[12]), (12, 0, "Eliminado"))
        baja = next(f for f in libro["Movimientos"].iter_rows(min_row=6, values_only=True) if f[5] == "Baja")
        self.assertEqual((baja[3], baja[6], baja[7]), ("Gel", "Eliminación del producto", -12))
        # La baja con unidades también sale en la guía de salida
        r = self.client.get(reverse("inventario:guia_salida"))
        self.assertContains(r, "Eliminación del producto")

    def test_guia_de_salida_solo_salidas_con_firmas(self):
        r = self.client.get(reverse("inventario:guia_salida"), {"tipo": "entradas"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.context["salidas"]), 2)  # siempre salidas, aunque el filtro diga otra cosa
        self.assertEqual(r.context["total_unidades"], 3)
        self.assertEqual(r.context["por_motivo"], [("Pérdida", 1), ("Uso interno", 2)])
        self.assertRegex(r.context["folio"], r"^GS-\d{8}-\d{6}$")
        for texto in ("Guía de salida de productos", "Entregado por", "Recibido por",
                      "V°B° Administración", "No es una guía de despacho electrónica"):
            self.assertContains(r, texto)
        self.assertNotContains(r, "Compra</td>")

    def test_empleado_puede_exportar_y_sin_sesion_no(self):
        self.client.post(reverse("inventario:salir"))
        r = self.client.get(reverse("inventario:auditoria_excel"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("inventario:acceso"), r["Location"])
        self.client.post(reverse("inventario:acceso"), {"email": "camila@rgbeauty.com", "password": "clave12345"})
        self.assertEqual(self.client.get(reverse("inventario:guia_salida")).status_code, 200)
