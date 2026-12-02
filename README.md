# RG Beauty · Gestión de inventario (Django 6.1)

Frontend completo del sistema RG Beauty, construido con **Django 6.1** y **Bootstrap 5.3**
a partir del diseño en Figma (Acceso, Resumen, Catálogo, Registrar producto y Ajuste de stock,
en escritorio y móvil). Reemplaza la interfaz de Streamlit (`app.py`) y conserva la lógica
de `crud.py`, `auth.py` y la base MySQL de `Script sql.sql`.

## Requisitos

- Python 3.12 o superior (Django 6.1 lo exige)
- MySQL con la base `RGbeauty` creada con `db/esquema_rgbeauty.sql`

## Puesta en marcha (con MySQL)

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (en Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

La clave de MySQL no está en el código: defínela como variable de entorno antes de
arrancar. En `.env.example` están todas las variables disponibles.

```bash
set RG_DB_USER=root
set RG_DB_PASSWORD=tu_clave
set RG_DB_HOST=localhost
```

Luego:

```bash
python manage.py crear_admin      # crea tu primer usuario Admin (si aún no tienes uno)
python manage.py runserver
```

Abre http://127.0.0.1:8000. Los usuarios creados antes desde Streamlit siguen sirviendo:
las contraseñas usan el mismo hash bcrypt.

> No hace falta `migrate`: Django trabaja sobre las tablas existentes (`managed = False`)
> y la sesión se guarda en una cookie firmada, así que no se crean tablas nuevas en `RGbeauty`.

## Probar sin MySQL (datos de ejemplo)

```bash
set RG_DB=sqlite
python manage.py cargar_demo
python manage.py runserver
```

Entra con `ana@rgbeauty.com` / `rgbeauty2026` (Admin) o `camila@rgbeauty.com` /
`rgbeauty2026` (Empleado). `cargar_demo` también funciona sobre MySQL si la base está vacía.

## Pantallas

| Ruta | Pantalla | Viene de |
|---|---|---|
| `/acceso/` | Acceso con correo y contraseña | `auth.py` |
| `/` | Resumen: indicadores, notificaciones preventivas, stock | Figma |
| `/catalogo/` | Catálogo con búsqueda (nombre, marca o código RG-001), filtro por marca y estado | Buscar producto |
| `/productos/nuevo/` | Registrar producto (+ auditoría de registro) | `agregar_producto` |
| `/productos/<id>/editar/` | Editar nombre, marca y descripción (fecha no editable) | `editar_producto` |
| `/productos/<id>/eliminar/` | Eliminar (solo Admin, con confirmación) | `eliminar_producto` |
| `/ajuste/` | Ajuste de stock: sumar/restar, motivo, vista previa y auditoría | `editar_producto` |
| `/auditoria/` | Auditoría: todos los cambios de stock con stock inicial y final, fecha, hora y usuario | `Auditoria_registro` / `Auditoria_edicion` |
| `/usuarios/` | Crear usuarios con contraseña cifrada (solo Admin) | `agregar_usuario` |

## Reglas del negocio

- Un producto se **bloquea** cuando la fecha actual sobrepasa su vencimiento (igual que en
  `crud.py`). El bloqueo se revisa cada vez que se abre el resumen, el catálogo o el ajuste.
- Los productos vencidos **no admiten ajustes** de stock.
- **Stock bajo**: productos vigentes con 5 unidades o menos.
- **Por vencer**: aviso con 30 días de anticipación.
- Cada registro, edición y ajuste queda en `Auditoria_registro` / `Auditoria_edicion`
  a nombre del usuario con sesión iniciada (ya no se usa el usuario simulado `id = 1`).

Estos valores se cambian en `rgbeauty/settings.py` (`RG_STOCK_CRITICO`, `RG_DIAS_AVISO`, `RG_SEDE`).

### Cambio respecto a `crud.py`

En `Auditoria_edicion.cantidad_ajustada` se guarda la **variación** del movimiento
(+2, −1…) en lugar del stock nuevo, para poder mostrar "2 → 4 unidades" en el registro de
auditoría. Las ediciones de datos sin cambio de stock se guardan con `0` y motivo
"Edición de datos". Los movimientos antiguos guardados con el formato anterior se verán
con cifras de "antes → después" incorrectas.

### Hora de los cambios

`fecha_ajuste` y `fecha_registro` pasaron de `DATE` a `DATETIME(6)` para guardar también la hora
(en hora de Chile). Si tu base se creó antes, actualízala una vez (no borra datos):

```bash
python manage.py actualizar_bd     # MySQL o SQLite (con set RG_DB=sqlite)
```

En MySQL también puedes ejecutar `db/migracion_hora_auditoria.sql` desde Workbench.
Los cambios antiguos quedan a las 00:00 y en Auditoría se ven con hora "—".

## Estructura

```
rgbeauty/            configuración (settings, urls)
inventario/
  models.py          tablas existentes de MySQL
  servicios.py       lógica de crud.py (con transacciones)
  sesion.py          inicio de sesión bcrypt (auth.py) y permisos
  forms.py, views.py, urls.py
  templatetags/rg.py fechas en español, insignias de estado
  management/commands/  cargar_demo, crear_admin
templates/           pantallas (Bootstrap 5.3 + Bootstrap Icons)
static/css/rg.css    colores y estilos del diseño
static/js/ajuste.js  vista previa en vivo del ajuste
db/esquema_rgbeauty.sql
```

## Pruebas

```bash
set RG_DB=sqlite
python manage.py test
```

## Antes de publicar

Define `RG_SECRET_KEY` (clave larga y secreta), `RG_DEBUG=0` y `RG_ALLOWED_HOSTS` con tu dominio,
y ejecuta `python manage.py collectstatic`.

## Copia en Cloud Firestore (opcional)

La aplicación puede copiar cada operación en Cloud Firestore después de que MySQL la confirma.
Se activa con `RG_FIREBASE=1` y la clave de la cuenta de servicio en `firebase-credenciales.json`
(ese archivo nunca se sube al repositorio). Los pasos, la equivalencia entre tablas y colecciones
y el comando `python manage.py sincronizar_firebase` están en [docs/firebase.md](docs/firebase.md).

