from django.core.management.base import BaseCommand, CommandError

from inventario import nube


class Command(BaseCommand):
    help = (
        "Copia MySQL a Cloud Firestore (usuarios, productos y auditorías). Úsalo la primera vez, "
        "después de cargar_demo o de cambios hechos directo en Workbench, o si Firebase estuvo sin conexión."
    )

    def add_arguments(self, parser):
        parser.add_argument("--verificar", action="store_true",
                            help="Solo compara cuántas filas hay en MySQL y cuántos documentos en Firestore.")
        parser.add_argument("--purgar", action="store_true",
                            help="Borra de Firestore los documentos que ya no existen en MySQL.")

    def handle(self, *args, **opts):
        if not nube.activo():
            raise CommandError("Firebase está desactivado. Define RG_FIREBASE=1 (ver docs/firebase.md).")
        try:
            if not opts["verificar"]:
                nube.sincronizar(purgar=opts["purgar"], salida=self.stdout.write)
            iguales = True
            self.stdout.write(f"{'Colección':<20}{'MySQL':>8}{'Firestore':>11}")
            for col, mysql, firestore in nube.comparar():
                iguales &= mysql == firestore
                self.stdout.write(f"{col:<20}{mysql:>8}{firestore:>11}")
        except FileNotFoundError as e:
            raise CommandError(f"No encuentro la credencial de Firebase: {e.filename}") from e
        if iguales:
            self.stdout.write(self.style.SUCCESS("MySQL y Firestore tienen la misma cantidad de registros."))
        else:
            self.stdout.write(self.style.WARNING(
                "Hay diferencias. Ejecuta sincronizar_firebase (con --purgar si hay documentos de más)."))
