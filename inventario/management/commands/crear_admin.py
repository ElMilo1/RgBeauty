from getpass import getpass

from django.core.management.base import BaseCommand, CommandError

from inventario.models import Usuario
from inventario.servicios import agregar_usuario


class Command(BaseCommand):
    help = "Crea un usuario Admin en la tabla Usuarios (contraseña cifrada con bcrypt)."

    def add_arguments(self, parser):
        parser.add_argument("--nombre")
        parser.add_argument("--email")

    def handle(self, *args, **opts):
        nombre = opts["nombre"] or input("Nombre: ").strip()
        email = (opts["email"] or input("Correo: ")).strip().lower()
        if not nombre or not email:
            raise CommandError("Nombre y correo son obligatorios.")
        if any(u.email.strip().lower() == email for u in Usuario.objects.all()):
            raise CommandError("Ya existe un usuario con ese correo.")
        clave = getpass("Contraseña (mín. 8): ")
        if len(clave) < 8 or clave != getpass("Repite la contraseña: "):
            raise CommandError("La contraseña es muy corta o no coincide.")
        agregar_usuario(nombre, email, clave, Usuario.ROL_ADMIN)
        self.stdout.write(self.style.SUCCESS(f"Administrador {nombre} creado."))
