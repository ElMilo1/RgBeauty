"""Las tablas son managed=False: en pruebas las creamos con el mismo esquema."""
from django.db import connection
from django.test.runner import DiscoverRunner


class RunnerConTablas(DiscoverRunner):
    def setup_databases(self, **kwargs):
        resultado = super().setup_databases(**kwargs)
        from inventario.management.commands.cargar_demo import MODELOS

        with connection.schema_editor() as editor:
            for modelo in MODELOS:
                editor.create_model(modelo)
        return resultado
