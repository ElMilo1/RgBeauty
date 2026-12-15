# RG Beauty Spa · Gestión de inventario

Sistema web para controlar el inventario de productos de RG Beauty Spa: qué hay, qué está por
vencer, qué se usó y quién lo movió. Está hecho con **Django 6.1** y **Bootstrap 5.3** a partir del
prototipo en Figma, funciona en computador y en celular, guarda todo en **MySQL** y, si se activa,
copia cada operación en **Cloud Firestore** (Firebase).

Proyecto Integrado, INACAP · Equipo: Benjamín Guzmán (documentación), Martina Campusano (base de
datos) y Milowan Martínez (programación).

## Qué hace

- **Resumen**: total de productos, stock crítico (5 unidades o menos), vencidos y avisos de lo que
  vence en los próximos 30 días.
- **Catálogo** con búsqueda mientras escribes (nombre, marca o código RG-001), filtro por marca y
  por estado.
- **Registro de productos** con fecha de vencimiento, de compra y de elaboración.
- **Ajuste de stock** (sumar o restar) con motivo obligatorio y vista previa. Los productos vencidos
  quedan bloqueados.
- **Auditoría** de cada movimiento con motivo, stock antes y después, fecha, hora y usuario, con
  filtros por fechas, entradas o salidas, producto y usuario.
- **Exportación a Excel** y **guía de salida** imprimible a partir de la auditoría.
- **Eliminación sin pérdida de historial**: un producto eliminado sale del inventario, pero sus
  movimientos siguen en la auditoría con su nombre y código.
- Dos perfiles: **Administrador** (todo) y **Empleado** (no elimina productos ni gestiona usuarios).

## Requisitos

| Herramienta | Versión | Para qué |
|---|---|---|
| Python | 3.12 o superior | Django 6.1 lo exige |
| MySQL Server y Workbench | 8.x | Base `RGbeauty` (también funciona con MariaDB 10.11) |
| Dependencias de Python | `requirements.txt` | Django 6.1.3, bcrypt, mysqlclient, firebase-admin y openpyxl |
| Proyecto de Firebase con Cloud Firestore | — | Solo si se activa la copia en la nube |
| Navegador con internet | Chrome, Edge o Firefox | Bootstrap y sus íconos se cargan desde CDN |

## Instalación con MySQL

1. **Crea la base.** En MySQL Workbench ejecuta estos scripts de la carpeta `db/`, en este orden:

   | Script | Qué hace |
   |---|---|
   | `esquema_rgbeauty.sql` | Crea `RGbeauty` con `Usuarios`, `Productos`, `Auditoria_registro` y `Auditoria_edicion` |
   | `optimizacion_indices.sql` | Correo único, rol `ENUM`, stock no negativo e índices de vencimiento y marca |
   | `migracion_fechas_producto.sql` | Fechas de compra y de elaboración, con su índice y el control del orden |
   | `migracion_borrado_logico.sql` | Columna `eliminado_en` y auditorías protegidas (`ON DELETE RESTRICT`) |

   Si tu base ya tiene datos, los tres últimos también sirven. Antes del segundo, revisa que no
   haya correos repetidos. En vez de los dos últimos puedes correr `python manage.py actualizar_bd`
   (paso 4), que hace lo mismo.

2. **Instala las dependencias** en un entorno virtual:

   ```bash
   python -m venv .venv
   .venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Define la clave de MySQL**, y las demás variables si no usas los valores por defecto:

   ```bash
   set RG_DB_PASSWORD=tu_clave        # Linux/Mac: export RG_DB_PASSWORD=tu_clave
   ```

4. **Pon al día la base, crea el primer administrador y arranca:**

   ```bash
   python manage.py actualizar_bd
   python manage.py crear_admin
   python manage.py runserver
   ```

5. Abre http://127.0.0.1:8000 e inicia sesión.

No hace falta `migrate`: Django trabaja sobre las tablas existentes (`managed = False`) y la sesión
se guarda en una cookie firmada. Los usuarios creados antes desde Streamlit siguen sirviendo,
porque las contraseñas usan el mismo hash bcrypt.

### Si ya tenías el proyecto instalado

```bash
git pull
pip install -r requirements.txt
python manage.py actualizar_bd
```

`actualizar_bd` revisa la base y agrega solo lo que falta: hora en la auditoría, fechas de compra
y elaboración, y borrado lógico. Se puede correr varias veces sin problema.

## Probar sin MySQL (datos de ejemplo)

```bash
set RG_DB=sqlite                     # Linux/Mac: export RG_DB=sqlite
set RG_DEMO_CLAVE=una_clave_larga    # opcional
python manage.py cargar_demo
python manage.py runserver
```

Crea una base local con 8 productos y dos usuarios ficticios: `ana@rgbeauty.com` (Admin) y
`camila@rgbeauty.com` (Empleado). La contraseña es la de `RG_DEMO_CLAVE`. Si no la defines,
`cargar_demo` genera una al azar y la muestra una sola vez en la consola. `cargar_demo --forzar`
borra los datos y carga todo de nuevo desde RG-001.

## Variables de entorno

Ningún secreto está en el código. La lista completa, sin valores, está en `.env.example`.

| Variable | Ejemplo | Descripción |
|---|---|---|
| `RG_DB` | `mysql` o `sqlite` | Motor. `sqlite` usa una base local de prueba |
| `RG_DB_NAME` / `RG_DB_USER` | `RGbeauty` / `root` | Base y usuario de MySQL |
| `RG_DB_PASSWORD` | *(tu clave)* | Clave de MySQL. No tiene valor por defecto |
| `RG_DB_HOST` / `RG_DB_PORT` | `localhost` / `3306` | Servidor de MySQL |
| `RG_SECRET_KEY` | *(clave larga aleatoria)* | Firma de sesiones. Obligatoria con `RG_DEBUG=0` |
| `RG_DEBUG` | `1` o `0` | `1` en desarrollo, `0` en producción |
| `RG_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Dominios permitidos |
| `RG_DEMO_CLAVE` | *(opcional)* | Contraseña de los usuarios de `cargar_demo` |
| `RG_FIREBASE` | `1` | Activa la copia en Firestore (por defecto apagada) |
| `RG_FIREBASE_CREDENCIALES` | `C:\ruta\firebase-credenciales.json` | Clave de la cuenta de servicio. Por defecto, `firebase-credenciales.json` en la raíz |

En Windows se definen con `set VARIABLE=valor` y en Linux o Mac con `export VARIABLE=valor`. Duran
mientras esa consola esté abierta.

## Pantallas

| Ruta | Pantalla | Permiso |
|---|---|---|
| `/acceso/` | Inicio de sesión | Público |
| `/` | Resumen: indicadores, avisos de vencimiento y stock | Sesión |
| `/catalogo/` | Catálogo con búsqueda, filtro por marca y por estado, fecha de compra y elaboración | Sesión |
| `/productos/nuevo/` | Registrar producto (crea también su registro de auditoría) | Sesión |
| `/productos/<id>/editar/` | Editar nombre, marca y descripción; completar compra y elaboración si faltan | Sesión |
| `/productos/<id>/eliminar/` | Eliminar del inventario, con confirmación (conserva el historial) | Admin |
| `/ajuste/` | Sumar o restar stock con motivo, vista previa y movimientos del producto | Sesión |
| `/auditoria/` | Historial de movimientos con filtros | Sesión |
| `/auditoria/excel/` | Descarga en Excel con los filtros aplicados | Sesión |
| `/auditoria/guia-salida/` | Guía de salida imprimible | Sesión |
| `/usuarios/` | Crear usuarios con contraseña cifrada | Admin |

## Reglas del negocio

- Un producto se **bloquea** cuando la fecha actual pasa su vencimiento. Los vencidos no admiten
  ajustes de stock.
- **Stock bajo**: productos vigentes con 5 unidades o menos. **Por vencer**: aviso con 30 días de
  anticipación. Se cambian en `rgbeauty/settings.py` (`RG_STOCK_CRITICO`, `RG_DIAS_AVISO`).
- **Fechas de un producto**: la de compra es obligatoria y la de elaboración, opcional. Ninguna
  puede ser posterior a hoy, la elaboración no puede ser posterior a la compra y tiene que ser
  anterior al vencimiento. Una vez guardadas no se cambian, igual que el vencimiento. Los
  productos registrados antes de existir estas fechas pueden completarlas una sola vez.
- Cada registro, edición, ajuste y eliminación queda en `Auditoria_registro` o
  `Auditoria_edicion`, a nombre de quien tiene la sesión iniciada.
- Después de 5 intentos de acceso fallidos con el mismo correo, ese correo queda bloqueado
  15 minutos desde ese equipo (`RG_MAX_INTENTOS`, `RG_BLOQUEO_SEGUNDOS`).

### Eliminar un producto sin perder su auditoría

Antes, eliminar un producto borraba su fila y las auditorías quedaban con el producto en `NULL`.
El historial seguía, pero ya no se sabía de qué producto era. Ahora la eliminación es un
**borrado lógico**:

1. El producto se marca con `eliminado_en` (fecha y hora) y deja de aparecer en el Resumen, el
   Catálogo, el Ajuste y la edición.
2. Las unidades que le quedaban se registran como un movimiento **"Eliminación del producto"**
   (tipo *Baja*) a nombre de quien lo eliminó, y su stock queda en 0.
3. En Auditoría, sus movimientos siguen mostrando nombre, código y marca, con la nota "Eliminado
   el …". El filtro de producto también lista los eliminados.
4. En MySQL, las auditorías apuntan a `Productos` con `ON DELETE RESTRICT`: nadie puede borrar
   desde Workbench un producto que tiene historial. En la aplicación, lo mismo hace `PROTECT`.

Los movimientos de productos que se borraron antes de este cambio no se pueden recuperar desde
MySQL. Si la copia en Firestore estaba activa, ahí conservan el nombre (`producto_nombre`).

### Exportar la auditoría y guía de salida

Los dos botones de Auditoría usan los filtros que estén aplicados.

- **Exportar a Excel** descarga `auditoria_rgbeauty_AAAAMMDD_HHMM.xlsx` con dos hojas:
  - *Movimientos*: cada cambio con su tipo, motivo, stock antes y después, usuario y las fechas de
    elaboración, compra y vencimiento del producto.
  - *Productos*: por producto, entradas, uso interno, pérdidas y bajas del período, días desde la
    compra, stock actual y estado. Aparecen todos, también los vencidos sin movimientos y los
    eliminados.
- **Guía de salida** abre un documento para imprimir o guardar como PDF, de tamaño carta o A4. Trae
  las salidas del período en orden cronológico (uso interno, pérdidas y bajas), el total por
  motivo, espacio para observaciones y las firmas de quien entrega, quien recibe y la
  administración. El folio (`GS-AAAAMMDD-HHMMSS`) es la fecha y hora de emisión. Es un documento
  interno: no reemplaza una guía de despacho electrónica del SII.

### Cómo se guardan los movimientos

`Auditoria_edicion.cantidad_ajustada` guarda la **variación** del movimiento (+2, −1…), no el stock
nuevo, y el stock antes y después se reconstruye desde el stock actual. Las ediciones de datos sin
cambio de stock se guardan con `0` y motivo "Edición de datos". `fecha_ajuste` y `fecha_registro`
son `DATETIME(6)` para guardar también la hora de Chile; en bases antiguas, `actualizar_bd` las
convierte sin borrar datos (los cambios viejos quedan a las 00:00 y se ven con hora "—").

## Copia en Cloud Firestore (opcional)

Con `RG_FIREBASE=1`, cada vez que MySQL confirma una operación, `inventario/nube.py` escribe el
mismo dato en Firestore (colecciones `usuarios`, `productos`, `auditoria_registro` y
`auditoria_edicion`). Las contraseñas nunca se copian. MySQL sigue siendo la base principal: si
Firestore falla, la operación queda guardada igual, el error se anota en el log y ninguna escritura
espera más de 10 segundos.

```bash
set RG_FIREBASE=1
python manage.py sincronizar_firebase              # copia lo que ya hay en MySQL
python manage.py sincronizar_firebase --verificar  # compara cantidades en ambas bases
```

La clave de la cuenta de servicio (`firebase-credenciales.json`) **nunca se sube al repositorio** y
está en `.gitignore`. Cómo obtenerla, las reglas de seguridad (`firestore.rules`) y la equivalencia
entre tablas y colecciones están en [docs/firebase.md](docs/firebase.md).

## Comandos

| Comando | Para qué |
|---|---|
| `python manage.py crear_admin` | Crea un administrador (pide la contraseña dos veces) |
| `python manage.py actualizar_bd` | Pone al día una base creada con una versión anterior |
| `python manage.py cargar_demo [--forzar]` | Carga los datos de ejemplo |
| `python manage.py sincronizar_firebase [--verificar] [--purgar]` | Copia MySQL a Firestore o compara ambas |
| `python manage.py test` | Corre las pruebas automáticas (con `RG_DB=sqlite`) |

## Respaldo y restauración

```bash
mysqldump -u root -p RGbeauty > respaldo_rgbeauty_AAAAMMDD.sql
mysql -u root -p RGbeauty < respaldo_rgbeauty_AAAAMMDD.sql
```

Si usas Firestore, después de restaurar ejecuta `python manage.py sincronizar_firebase --purgar`
para que la copia en la nube quede igual a MySQL.

## Pruebas

```bash
set RG_DB=sqlite
python manage.py test -v 2
```

Son 43 pruebas que se ejecutan en unos 20 segundos sobre una base temporal, sin tocar los datos
reales. Cubren:

- acceso, permisos por rol y límite de intentos;
- reglas de stock y vencimiento;
- fechas de compra y elaboración;
- eliminación sin pérdida de historial;
- auditoría con filtros, exportación a Excel y guía de salida;
- pantallas e identidad de marca;
- los comandos `actualizar_bd` y `cargar_demo`;
- la copia en Firestore, con un Firestore simulado en memoria (no necesita internet ni
  credenciales).

Las pruebas están pensadas para SQLite. Contra MySQL, tres pruebas antiguas fallan por diferencias
entre los motores; las funciones nuevas se probaron también en MariaDB 10.11.

## Desarrollo y producción

| Aspecto | Desarrollo | Producción |
|---|---|---|
| `RG_DEBUG` | `1` (errores detallados) | `0` (mensajes genéricos) |
| `RG_SECRET_KEY` | Clave local de desarrollo | Obligatoria: sin ella la aplicación no arranca |
| Cookies | Sin HTTPS | Solo por HTTPS (`SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`) |
| Servidor | `python manage.py runserver` | Servidor WSGI (por ejemplo, Gunicorn) detrás de HTTPS, después de `collectstatic` |
| Base de datos | MySQL local o SQLite | MySQL administrado, más Firestore si se activa |

## Identidad visual

La interfaz sigue el manual de marca de RG Beauty Spa (diseño de Vanessa Robles):

| Elemento | Uso en la app |
|---|---|
| Rosa `#ca8c91` (C18 M50 Y30 K5) | Logo, avatar, íconos, bordes y barras |
| Beige `#e1d5c9` (C13 M17 Y21) | Panel de acceso, encabezados de tabla, pie de tarjetas |
| Salvia `#c2d0b7` (C28 M11 Y32) | Recuadro de consejo y estado «Disponible» |
| Carbón `#333333` | Texto |
| Poppins | Párrafos, formularios y tablas |
| FreightBig Pro | Títulos; si no está instalada se usa Cormorant Garamond, que es libre |

El rosa de marca sobre blanco tiene un contraste de 2,7:1, bajo el mínimo de 4,5:1 que pide WCAG AA
para texto. Por eso botones y enlaces usan tonos más oscuros del mismo rosa (`#9e5a61` y
`#8e4c54`). Los logos están en `static/img/marca/` en SVG y PNG, y las fuentes se sirven desde
`static/fuentes/` (licencia SIL OFL).

## Estructura

```
rgbeauty/                configuración (settings, urls)
inventario/
  models.py              tablas de MySQL (Productos con borrado lógico)
  servicios.py           reglas de negocio, con transacciones
  exportar.py            auditoría a Excel (openpyxl)
  nube.py                copia en Cloud Firestore después de cada operación
  sesion.py              inicio de sesión con bcrypt y permisos por rol
  forms.py, views.py, urls.py
  templatetags/rg.py     fechas en español e insignias de estado
  management/commands/   cargar_demo, crear_admin, actualizar_bd, sincronizar_firebase
  tests.py               pruebas automáticas
  test_runner.py         crea las tablas en la base de pruebas
templates/               pantallas (Bootstrap 5.3 + Bootstrap Icons) y guía de salida
static/css/              estilos de la marca (rg.css), fuentes (fuentes.css) e impresión de la guía (guia.css)
static/img/marca/        logos, diamante y favicon
static/fuentes/          archivos de fuentes y sus licencias
static/js/               vista previa del ajuste y búsqueda en tiempo real
db/
  esquema_rgbeauty.sql            creación del esquema MySQL
  optimizacion_indices.sql        correo único, índices, CHECK de stock y tipos acotados
  migracion_hora_auditoria.sql    DATE -> DATETIME(6) en bases antiguas
  migracion_fechas_producto.sql   fecha de compra y de elaboración
  migracion_borrado_logico.sql    eliminado_en y auditorías con ON DELETE RESTRICT
  firestore_ejemplo.json          ejemplo de documento por colección
docs/firebase.md         integración con Firestore paso a paso
firestore.rules          reglas de seguridad de Firestore
.env.example             variables de entorno, sin valores
```
