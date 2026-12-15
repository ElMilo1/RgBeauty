"""
Exportación de la auditoría a Excel (.xlsx) con openpyxl.

Hoja "Movimientos": cada cambio de stock con su motivo, el stock antes y después
y las fechas de elaboración, compra y vencimiento del producto.
Hoja "Productos": por producto, cuánto entró y salió en el período y cuántos días
lleva desde la compra. Sirve para seguir el uso de cada producto en el tiempo y
para revisar qué se perdió o venció.
"""

from io import BytesIO

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .models import hoy

ROSA = "9E5A61"          # rosa oscuro de la marca (contraste AA con texto blanco)
BEIGE = "F4EEE7"
FORMATO_FECHA = "DD-MM-YYYY"


def _encabezado(hoja, titulo, filtros, usuario, columnas):
    ahora = timezone.localtime()
    hoja["A1"] = f"RG Beauty Spa · {titulo}"
    hoja["A1"].font = Font(bold=True, size=14, color=ROSA)
    hoja["A2"] = f"Generado el {ahora:%d-%m-%Y} a las {ahora:%H:%M} por {usuario.nombre}"
    hoja["A3"] = f"Filtros: {filtros}"
    for celda in ("A2", "A3"):
        hoja[celda].font = Font(color="6B6466")

    fila = 5
    borde = Border(bottom=Side(style="thin", color="D8CCC0"))
    for i, (nombre, ancho) in enumerate(columnas, start=1):
        c = hoja.cell(row=fila, column=i, value=nombre)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=ROSA)
        c.alignment = Alignment(vertical="center", wrap_text=True)
        c.border = borde
        hoja.column_dimensions[get_column_letter(i)].width = ancho
    hoja.row_dimensions[fila].height = 30
    hoja.freeze_panes = f"A{fila + 1}"
    # Si se imprime desde Excel: horizontal, a lo ancho de la hoja y con el encabezado en cada página
    hoja.page_setup.orientation = "landscape"
    hoja.sheet_properties.pageSetUpPr.fitToPage = True
    hoja.page_setup.fitToWidth = 1
    hoja.page_setup.fitToHeight = 0
    hoja.print_title_rows = f"{fila}:{fila}"
    return fila


def _fechas(hoja, fila, columnas):
    for col in columnas:
        hoja.cell(row=fila, column=col).number_format = FORMATO_FECHA


def _cebra(hoja, fila, total_columnas):
    if fila % 2 == 0:
        for col in range(1, total_columnas + 1):
            hoja.cell(row=fila, column=col).fill = PatternFill("solid", fgColor=BEIGE)


def libro_auditoria(cambios, filtros, usuario, productos):
    """
    Devuelve los bytes del .xlsx con las hojas Movimientos y Productos.
    productos: los que van en la hoja Productos (todos, o el filtrado), aunque no
    tengan movimientos en el período: así también aparecen los vencidos sin uso.
    """
    libro = Workbook()

    # --- Movimientos -----------------------------------------------------------
    hoja = libro.active
    hoja.title = "Movimientos"
    columnas = [("Fecha", 12), ("Hora", 8), ("Código", 10), ("Producto", 28), ("Marca", 14),
                ("Tipo", 10), ("Motivo", 16), ("Variación", 10), ("Stock inicial", 10),
                ("Stock final", 10), ("Usuario", 18), ("Elaboración", 12), ("Compra", 12),
                ("Vencimiento", 12)]
    inicio = _encabezado(hoja, "Auditoría de inventario", filtros, usuario, columnas)
    for n, c in enumerate(cambios, start=inicio + 1):
        local = timezone.localtime(c.fecha) if timezone.is_aware(c.fecha) else c.fecha
        p = c.producto
        hoja.append([
            local.date(),
            local.strftime("%H:%M") if local.time().hour or local.time().minute else "",
            p.codigo if p else "",
            p.nombre if p else "Producto eliminado",
            p.marca if p else "",
            "Registro" if c.es_registro else c.tipo,
            c.motivo,
            c.variacion,
            c.stock_antes,
            c.stock_despues,
            c.usuario.nombre if c.usuario else "",
            p.fecha_elaboracion if p else None,
            p.fecha_compra if p else None,
            p.fecha_vencimiento if p else None,
        ])
        _fechas(hoja, n, [1, 12, 13, 14])
        hoja.cell(row=n, column=8).number_format = "+0;-0;0"
        _cebra(hoja, n, len(columnas))
    if cambios:
        hoja.auto_filter.ref = f"A{inicio}:{get_column_letter(len(columnas))}{inicio + len(cambios)}"
    else:
        hoja.cell(row=inicio + 1, column=1, value="No hay movimientos con estos filtros.")

    # --- Productos -------------------------------------------------------------
    hoja = libro.create_sheet("Productos")
    columnas = [("Código", 10), ("Producto", 28), ("Marca", 14), ("Elaboración", 12),
                ("Compra", 12), ("Vencimiento", 12), ("Días desde la compra", 12),
                ("Entradas", 10), ("Uso interno", 10), ("Pérdidas", 10), ("Bajas", 10),
                ("Stock actual", 10), ("Estado", 12)]
    inicio = _encabezado(hoja, "Trazabilidad por producto", filtros, usuario, columnas)
    resumen = {p.id: {"p": p, "entradas": 0, "uso": 0, "perdida": 0, "baja": 0} for p in productos}
    for c in cambios:
        if c.producto is None or c.producto.id not in resumen:
            continue
        r = resumen[c.producto.id]
        if c.variacion > 0:
            r["entradas"] += c.variacion
        elif c.es_baja:
            r["baja"] += -c.variacion
        elif c.motivo == "Pérdida":
            r["perdida"] += -c.variacion
        elif c.variacion < 0:
            r["uso"] += -c.variacion
    estados = {"vencido": "Vencido", "stock_bajo": "Stock bajo", "disponible": "Disponible",
               "eliminado": "Eliminado"}
    for n, r in enumerate(sorted(resumen.values(), key=lambda r: r["p"].id), start=inicio + 1):
        p = r["p"]
        hoja.append([
            p.codigo, p.nombre, p.marca, p.fecha_elaboracion, p.fecha_compra, p.fecha_vencimiento,
            (hoy() - p.fecha_compra).days if p.fecha_compra else None,
            r["entradas"], r["uso"], r["perdida"], r["baja"], p.stock_actual, estados[p.estado],
        ])
        _fechas(hoja, n, [4, 5, 6])
        _cebra(hoja, n, len(columnas))
    if resumen:
        hoja.auto_filter.ref = f"A{inicio}:{get_column_letter(len(columnas))}{inicio + len(resumen)}"

    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()
