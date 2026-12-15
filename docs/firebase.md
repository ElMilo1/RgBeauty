# Firebase (Cloud Firestore) junto a MySQL

## Cómo trabajan juntas

| | MySQL (`RGbeauty`) | Firebase (Cloud Firestore) |
|---|---|---|
| Papel | Base principal: transacciones, claves foráneas, stock | Copia en la nube (NoSQL, documentos JSON) |
| Quién escribe | Django (`inventario/servicios.py`) | Django, **después** de que MySQL confirma (`inventario/nube.py`) |
| Si falla | La operación se cancela completa | Cada escritura espera como máximo 10 segundos; el error queda en el log y la app sigue; `sincronizar_firebase` lo corrige |

Flujo de una operación (por ejemplo, un ajuste de stock): `ajustar_stock` → transacción MySQL (producto + `Auditoria_edicion`) → *commit* → un lote escribe en Firestore `productos/{id}` y `auditoria_edicion/{id}`.

## Equivalencia tablas MySQL → colecciones Firestore

Cada tabla es una colección y el ID del documento es la clave primaria. Las claves foráneas se guardan igual que en MySQL (números), más una copia del nombre para leer la auditoría sin otra consulta.

### `Usuarios` → `usuarios/{idUsuarios}`

| Columna MySQL | Campo del documento | Tipo |
|---|---|---|
| `idUsuarios` (PK) | `id` | número |
| `nombre` | `nombre` | texto |
| `email` | `email` | texto |
| `rol` | `rol` | texto (`Admin` / `Empleado`) |
| `contrasena` | **no se copia** (el hash bcrypt no sale de MySQL) | — |

### `Productos` → `productos/{idProductos}`

| Columna MySQL | Campo del documento | Tipo |
|---|---|---|
| `idProductos` (PK) | `id` | número |
| *(calculado, como `Producto.codigo`)* | `codigo` | texto (`RG-001`) |
| `nombre` | `nombre` | texto |
| `marca` | `marca` | texto |
| `descripcion` | `descripcion` | texto |
| `stock_actual` | `stock_actual` | número |
| `fecha_vencimiento` (DATE) | `fecha_vencimiento` | texto ISO `AAAA-MM-DD` |
| `fecha_compra` (DATE, puede ser NULL) | `fecha_compra` | texto ISO `AAAA-MM-DD` o `null` |
| `fecha_elaboracion` (DATE, puede ser NULL) | `fecha_elaboracion` | texto ISO `AAAA-MM-DD` o `null` |
| `esta_bloqueado` (TINYINT) | `esta_bloqueado` | booleano |
| `eliminado_en` (DATETIME, puede ser NULL) | `eliminado_en` | Timestamp o `null` (`null` = sigue en el inventario) |

### `Auditoria_registro` → `auditoria_registro/{idAuditoria_registro}`

| Columna MySQL | Campo del documento | Tipo |
|---|---|---|
| `idAuditoria_registro` (PK) | `id` | número |
| `cantidad_registrada` | `cantidad_registrada` | número |
| `fecha_registro` (DATETIME(6)) | `fecha_registro` | Timestamp (UTC) |
| `observacion` | `observacion` | texto o `null` |
| `Usuarios_idUsuarios` (FK) | `usuario_id` | número o `null` |
| `Productos_idProductos` (FK) | `producto_id` | número o `null` |
| *(copia)* | `usuario_nombre`, `producto_codigo`, `producto_nombre` | texto o `null` |

### `Auditoria_edicion` → `auditoria_edicion/{idAuditoria}`

| Columna MySQL | Campo del documento | Tipo |
|---|---|---|
| `idAuditoria` (PK) | `id` | número |
| `cantidad_ajustada` | `cantidad_ajustada` | número (variación: +2, −1; `0` = edición de datos) |
| `fecha_ajuste` (DATETIME(6)) | `fecha_ajuste` | Timestamp (UTC) |
| `motivo` | `motivo` | texto |
| `Usuarios_idUsuarios` (FK) | `usuario_id` | número o `null` |
| `Productos_idProductos` (FK) | `producto_id` | número o `null` |
| *(copia)* | `usuario_nombre`, `producto_codigo`, `producto_nombre` | texto o `null` |

Todos los documentos llevan además `sincronizado_en` (Timestamp): cuándo se copiaron por última vez.

### Relaciones

```
Usuarios 1 ───< Auditoria_registro >─── 1 Productos
Usuarios 1 ───< Auditoria_edicion  >─── 1 Productos
   usuario_id  (ON DELETE NO ACTION)      producto_id (ON DELETE RESTRICT)
```

* `usuario_id` / `producto_id` apuntan al `id` de `usuarios` / `productos`.
* Eliminar un producto es un borrado lógico: la fila sigue en MySQL con `eliminado_en` y stock 0, y se agrega un movimiento "Eliminación del producto". En Firestore, `productos/{id}` se actualiza con `eliminado_en` (no se borra) y sus auditorías conservan `producto_id`.
* Los movimientos de productos borrados antes de este cambio quedaron con `producto_id: null`; en Firestore todavía tienen `producto_nombre` y `producto_codigo`.

Ejemplo de cada documento: `db/firestore_ejemplo.json`.

## Puesta en marcha

1. En la consola de Firebase crea un proyecto (o pide acceso a `rgbeauty-database`) y activa **Cloud Firestore**.
2. Genera una clave de cuenta de servicio (Configuración del proyecto → Cuentas de servicio → *Generar nueva clave privada*) y guarda el JSON como `firebase-credenciales.json` en la raíz del proyecto. **No lo subas a GitHub ni lo compartas por chat** (ya está en `.gitignore`).
3. En la pestaña *Reglas* de Firestore pega el contenido de `firestore.rules` (bloquea todo acceso directo; el servidor usa el Admin SDK, que no pasa por las reglas).
4. Instala y activa:

```bash
pip install -r requirements.txt
set RG_FIREBASE=1                      # Linux/Mac: export RG_FIREBASE=1
set RG_FIREBASE_CREDENCIALES=C:\ruta\firebase-credenciales.json   # opcional si el archivo está en la raíz
python manage.py sincronizar_firebase            # copia lo que ya hay en MySQL
python manage.py sincronizar_firebase --verificar
python manage.py runserver
```

Desde ahí, cada registro, edición, ajuste, eliminación y usuario nuevo se refleja solo.

## Cuándo usar `sincronizar_firebase`

* La primera vez, y después de `cargar_demo` o de cambios hechos directo en Workbench (esos no pasan por Django).
* Si Firebase estuvo sin conexión (el log mostrará *"Firebase: no se pudo..."*).
* `--purgar` borra de Firestore los documentos que ya no existen en MySQL.
* `--verificar` muestra cuántas filas/documentos hay en cada lado.

## Límites a tener presentes

* La copia es en un solo sentido (MySQL → Firestore). Las pantallas siguen leyendo de MySQL; no edites documentos a mano en Firestore.
* No hay transacción conjunta entre las dos bases: si Firestore falla justo después del *commit* de MySQL, queda un desfase hasta la siguiente sincronización.
* Con `RG_FIREBASE` sin definir todo funciona como antes (sin Firebase).
