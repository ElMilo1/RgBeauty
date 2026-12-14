# RG Beauty Spa · Gestión de inventario (Django 6.1)

Módulo de inventario de RG Beauty Spa construido con **Django 6.1** y **Bootstrap 5.3** a partir del
diseño en Figma (Acceso, Resumen, Catálogo, Registrar producto, Ajuste de stock y Auditoría, en
escritorio y móvil). Reemplaza la interfaz de Streamlit (`app.py`), conserva la lógica de `crud.py`
y `auth.py` y trabaja sobre la base MySQL del equipo. Opcionalmente copia cada operación en
**Cloud Firestore** (Firebase).

## Requisitos

| Herramienta | Versión | Para qué |
|---|---|---|
| Python | 3.12 o superior | Django 6.1 lo exige |
| MySQL Server y Workbench | 8.x | Base `RGbeauty` (también funciona con MariaDB 10.11) |
| Dependencias de Python | `requirements.txt` | Django 6.1.3, bcrypt, mysqlclient y firebase-admin |
| Proyecto de Firebase con Cloud Firestore | — | Solo si se activa la copia en la nube |
| Navegador e internet | Chrome, Edge o Firefox | Bootstrap, los íconos y la fuente se cargan desde CDN |

## Variables de entorno

Ningún secreto está en el código: todo se configura con variables de entorno. La lista completa,
sin valores, está en `.env.example`.

| Variable | Ejemplo | Descripción |
|---|---|---|
| `RG_DB` | `mysql` o `sqlite` | Motor. `sqlite` crea una base local de prueba |
| `RG_DB_NAME` / `RG_DB_USER` | `RGbeauty` / `root` | Base y usuario de MySQL |
| `RG_DB_PASSWORD` | *(tu clave)* | Clave de MySQL. No tiene valor por defecto |
| `RG_DB_HOST` / `RG_DB_PORT` | `localhost` / `3306` | Servidor de MySQL |
| `RG_SECRET_KEY` | *(clave larga aleatoria)* | Firma de sesiones. Obligatoria con `RG_DEBUG=0` |
| `RG_DEBUG` | `1` o `0` | `1` en desarrollo, `0` en producción |
| `RG_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Dominios permitidos |
| `RG_FIREBASE` | `1` | Activa la copia en Firestore (por defecto apagada) |
| `RG_DEMO_CLAVE` | *(opcional)* | Contraseña de los usuarios de `cargar_demo`. Si falta, se genera una al azar |
| `RG_FIREBASE_CREDENCIALES` | `C:\ruta\firebase-credenciales.json` | Clave de la cuenta de servicio. Por defecto, `firebase-credenciales.json` en la raíz |

En Windows se definen con `set VARIABLE=valor`; en Linux y Mac, con `export VARIABLE=valor`.
Duran mientras esa consola esté abierta.

## Instalación y ejecución con MySQL

1. Crea la base ejecutando en MySQL Workbench, en este orden, `db/esquema_rgbeauty.sql`,
   `db/optimizacion_indices.sql` y `db/migracion_fechas_producto.sql`. Resultado: el esquema
   `RGbeauty` con las tablas `Usuarios`, `Productos`, `Auditoria_registro` y `Auditoria_edicion`,
   con correo único, índices en `fecha_vencimiento`, `marca` y `fecha_compra`, la restricción de
   stock no negativo y la del orden de las fechas. En una base que ya tiene datos, los dos últimos
   scripts también sirven: antes del segundo, revisa que no haya correos repetidos.
2. Crea el entorno virtual e instala las dependencias:

   ```bash
   python -m venv .venv
   .venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. Define la clave de MySQL (y las demás variables si no usas los valores por defecto):

   ```bash
   set RG_DB_PASSWORD=tu_clave        # Linux/Mac: export RG_DB_PASSWORD=tu_clave
   ```

4. Crea el primer administrador y arranca:

   ```bash
   python manage.py crear_admin
   python manage.py runserver
   ```

5. Abre http://127.0.0.1:8000 e inicia sesión: debe aparecer el Resumen del inventario.

Los usuarios creados antes desde Streamlit siguen sirviendo, porque las contraseñas usan el mismo
hash bcrypt.

> No hace falta `migrate`: Django trabaja sobre las tablas existentes (`managed = False`) y la sesión
> se guarda en una cookie firmada, así que no se crean tablas nuevas en `RGbeauty`.

## Probar sin MySQL (datos de ejemplo)

```bash
set RG_DB=sqlite                     # Linux/Mac: export RG_DB=sqlite
python manage.py cargar_demo
python manage.py runserver
```

Usuarios ficticios: `ana@rgbeauty.com` (Admin) y `camila@rgbeauty.com` (Empleado). La contraseña
no está escrita en ningún archivo: `cargar_demo` genera una al azar y la muestra solo en la consola.
Para fijarla, usa `--clave` o la variable `RG_DEMO_CLAVE`. `cargar_demo` también funciona sobre MySQL
si la base está vacía, y `cargar_demo --forzar` borra los datos, reinicia los IDs (vuelven a partir
en RG-001) y carga todo de nuevo.

## Copia en Cloud Firestore (opcional)

Con `RG_FIREBASE=1`, después de que MySQL confirma cada operación, `inventario/nube.py` escribe el
mismo dato en Firestore (colecciones `usuarios`, `productos`, `auditoria_registro` y
`auditoria_edicion`). MySQL sigue siendo la base principal: si Firestore falla, la operación
queda guardada igual, el error se anota en el log y ninguna escritura espera más de 10 segundos.

```bash
set RG_FIREBASE=1
python manage.py sincronizar_firebase              # copia lo que ya hay en MySQL
python manage.py sincronizar_firebase --verificar  # compara cantidades en ambas bases
python manage.py runserver
```

La clave de la cuenta de servicio (`firebase-credenciales.json`) **nunca se sube al repositorio**
y ya está en `.gitignore`. Cómo obtenerla, las reglas de seguridad (`firestore.rules`) y la
equivalencia entre tablas y colecciones están en [docs/firebase.md](docs/firebase.md).

## Pantallas

| Ruta | Pantalla | Permiso |
|---|---|---|
| `/acceso/` | Acceso con correo y contraseña | Público |
| `/` | Resumen: indicadores, notificaciones preventivas y stock | Sesión |
| `/catalogo/` | Catálogo con búsqueda en tiempo real (nombre, marca o código RG-001), filtro por marca y estado | Sesión |
| `/productos/nuevo/` | Registrar producto con fechas de vencimiento, compra y elaboración (crea también la auditoría de registro) | Sesión |
| `/productos/<id>/editar/` | Editar nombre, marca y descripción. El vencimiento no se edita; compra y elaboración solo se completan si faltan | Sesión |
| `/productos/<id>/eliminar/` | Eliminar, con confirmación | Admin |
| `/ajuste/` | Ajuste de stock: sumar o restar, motivo, vista previa y auditoría del producto | Sesión |
| `/auditoria/` | Historial de cambios de stock con motivo, stock antes y después, fecha, hora y usuario. Filtros por fechas, entradas o salidas, producto y usuario | Sesión |
| `/auditoria/excel/` | Descarga en Excel (.xlsx) con los mismos filtros: hoja Movimientos y hoja Productos (trazabilidad) | Sesión |
| `/auditoria/guia-salida/` | Guía de salida imprimible con las salidas del período, totales por motivo y firmas | Sesión |
| `/usuarios/` | Crear usuarios con contraseña cifrada | Admin |

## Reglas del negocio

- Un producto se **bloquea** cuando la fecha actual sobrepasa su vencimiento (igual que en
  `crud.py`). El bloqueo se revisa cada vez que se abre el Resumen, el Catálogo o el Ajuste.
- Los productos vencidos **no admiten ajustes** de stock.
- **Stock bajo**: productos vigentes con 5 unidades o menos.
- **Por vencer**: aviso con 30 días de anticipación.
- Cada registro, edición y ajuste queda en `Auditoria_registro` / `Auditoria_edicion` a nombre
  del usuario con sesión iniciada.
- Después de 5 intentos de acceso fallidos con el mismo correo, ese correo queda bloqueado
  15 minutos desde ese equipo (`RG_MAX_INTENTOS`, `RG_BLOQUEO_SEGUNDOS`).

- **Fechas de un producto**: la de compra es obligatoria al registrar y la de elaboración es
  opcional. Ninguna puede ser posterior a hoy, la elaboración no puede ser posterior a la compra
  y debe ser anterior al vencimiento. Una vez guardadas no se cambian; los productos registrados
  antes de existir estas fechas pueden completarlas una sola vez desde Editar.

Estos valores se cambian en `rgbeauty/settings.py` (`RG_STOCK_CRITICO`, `RG_DIAS_AVISO`, `RG_SEDE`).

### Exportar la auditoría y guía de salida

Los botones de Auditoría usan los filtros que estén aplicados.

- **Exportar a Excel** descarga `auditoria_rgbeauty_AAAAMMDD_HHMM.xlsx` con dos hojas.
  *Movimientos* trae cada cambio con su motivo, stock antes y después, usuario y las fechas de
  elaboración, compra y vencimiento del producto. *Productos* resume por producto las entradas,
  el uso interno y las pérdidas del período, los días desde la compra y el estado (incluye los
  vencidos aunque no tengan movimientos).
- **Guía de salida** abre un documento listo para imprimir o guardar como PDF con las salidas
  (uso interno y pérdidas) en orden cronológico, el total por motivo, espacio para observaciones
  y firmas de quien entrega, quien recibe y la administración. El folio (`GS-AAAAMMDD-HHMMSS`)
  es la fecha y hora de emisión. Es un documento interno: no reemplaza una guía de despacho
  electrónica del SII.

### Cambio respecto a `crud.py`

En `Auditoria_edicion.cantidad_ajustada` se guarda la **variación** del movimiento (+2, −1…) en
lugar del stock nuevo, para poder mostrar "2 → 4 unidades" en la auditoría. Las ediciones de datos
sin cambio de stock se guardan con `0` y motivo "Edición de datos". Los movimientos antiguos
guardados con el formato anterior se ven con cifras de "antes → después" incorrectas.

### Hora de los cambios

`fecha_ajuste` y `fecha_registro` son `DATETIME(6)` para guardar también la hora (en hora de Chile).
Si tu base se creó cuando eran `DATE`, actualízala una vez (no borra datos):

```bash
python manage.py actualizar_bd
```

El mismo comando agrega a `Productos` las columnas `fecha_elaboracion` y `fecha_compra` si tu base
no las tiene (en MySQL, también su índice y su restricción). En MySQL también puedes ejecutar
`db/migracion_hora_auditoria.sql` y `db/migracion_fechas_producto.sql` desde Workbench. Los cambios
antiguos quedan a las 00:00 y en Auditoría se ven con hora "—".

## Respaldo y restauración

```bash
mysqldump -u root -p RGbeauty > respaldo_rgbeauty_AAAAMMDD.sql
mysql -u root -p RGbeauty < respaldo_rgbeauty_AAAAMMDD.sql
```

Si usas Firestore, después de restaurar ejecuta `python manage.py sincronizar_firebase --purgar`
para que la copia en la nube quede igual a MySQL.

## Desarrollo y producción

| Aspecto | Desarrollo | Producción |
|---|---|---|
| `RG_DEBUG` | `1` (errores detallados) | `0` (mensajes genéricos) |
| `RG_SECRET_KEY` | Clave local de desarrollo | Obligatoria: sin ella la aplicación no arranca |
| Cookies | Sin HTTPS | Solo por HTTPS (`SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`) |
| Servidor | `python manage.py runserver` | Servidor WSGI (por ejemplo, Gunicorn) detrás de HTTPS, después de `python manage.py collectstatic` |
| Base de datos | MySQL local o SQLite | MySQL administrado en la nube, más Firestore si se activa |

## Identidad visual

La interfaz usa el manual de marca de RG Beauty Spa (diseño de Vanessa Robles):

| Elemento | Uso en la app |
|---|---|
| Rosa `#ca8c91` (C18 M50 Y30 K5) | Logo, avatar, íconos de la pantalla de acceso, bordes y barras |
| Beige `#e1d5c9` (C13 M17 Y21) | Panel de acceso, encabezados de tabla, pie de tarjetas |
| Salvia `#c2d0b7` (C28 M11 Y32) | Recuadro de consejo y estado «Disponible» |
| Carbón `#333333` | Texto |
| Poppins | Párrafos, formularios y tablas |
| FreightBig Pro | Títulos; si no está instalada se usa Cormorant Garamond, que es libre |

El rosa de marca sobre blanco tiene un contraste de 2,7:1, bajo el mínimo de 4,5:1 que pide WCAG AA
para texto. Por eso botones y enlaces usan tonos más oscuros del mismo rosa (`#9e5a61`, 5,1:1, y
`#8e4c54`, 6,3:1), definidos en `static/css/rg.css`.

Los logos están en `static/img/marca/` en SVG (rosa, carbón y blanco, horizontal y vertical) y en
PNG para documentos. El favicon es el ícono circular del manual. Las fuentes se sirven desde
`static/fuentes/` (licencia SIL OFL), así que la app no depende de Google Fonts.

## Pruebas

```bash
set RG_DB=sqlite
python manage.py test
```

Son 41 pruebas: acceso, permisos y límite de intentos, reglas de stock y vencimiento, fechas de
compra y elaboración, pantallas e identidad de marca, auditoría con filtros, exportación a Excel y
guía de salida, los comandos `actualizar_bd` y `cargar_demo`, y la copia en Firestore (esta última con
un Firestore simulado en memoria, así que no necesitan conexión ni credenciales).

## Estructura

```
rgbeauty/                configuración (settings, urls)
inventario/
  models.py              tablas existentes de MySQL
  servicios.py           reglas de negocio de crud.py, con transacciones
  nube.py                copia en Cloud Firestore después de cada operación
  exportar.py            auditoría a Excel (openpyxl)
  sesion.py              inicio de sesión bcrypt (auth.py) y permisos por rol
  forms.py, views.py, urls.py
  templatetags/rg.py     fechas en español e insignias de estado
  management/commands/   cargar_demo, crear_admin, actualizar_bd, sincronizar_firebase
  tests.py               pruebas automáticas
  test_runner.py         crea las tablas en la base de pruebas
templates/               pantallas (Bootstrap 5.3 + Bootstrap Icons)
static/css/rg.css        paleta y estilos de la marca
static/css/fuentes.css   Poppins y Cormorant Garamond servidas localmente
static/css/guia.css      formato de impresión de la guía de salida
static/img/marca/        logos, diamante y favicon de RG Beauty Spa
static/fuentes/          archivos de fuentes y sus licencias
static/js/               vista previa del ajuste y búsqueda en tiempo real
db/
  esquema_rgbeauty.sql          creación del esquema MySQL
  optimizacion_indices.sql      correo único, índices, CHECK de stock y tipos acotados
  migracion_hora_auditoria.sql  DATE -> DATETIME(6) en bases antiguas
  migracion_fechas_producto.sql fecha de compra y de elaboración en Productos
  firestore_ejemplo.json        ejemplo de documento por colección
docs/firebase.md         integración con Firestore paso a paso
firestore.rules          reglas de seguridad de Firestore
.env.example             variables de entorno, sin valores
```
