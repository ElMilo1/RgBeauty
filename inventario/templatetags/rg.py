from datetime import datetime, time

from django import template
from django.utils import timezone
from django.utils.safestring import mark_safe

register = template.Library()

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def _local(valor):
    if isinstance(valor, datetime) and timezone.is_aware(valor):
        return timezone.localtime(valor)
    return valor


@register.filter
def fecha_corta(valor):
    """28 oct 2026"""
    if not valor:
        return ""
    valor = _local(valor)
    return f"{valor.day:02d} {MESES[valor.month - 1][:3]} {valor.year}"


@register.filter
def fecha_larga(valor):
    """Miércoles, 28 de octubre de 2026"""
    if not valor:
        return ""
    return f"{DIAS[valor.weekday()]}, {valor.day} de {MESES[valor.month - 1]} de {valor.year}"


@register.filter
def hora(valor):
    """14:35. Los cambios anteriores a guardar la hora quedaron a las 00:00:00 exactas: "—"."""
    if not isinstance(valor, datetime):
        return "—"
    valor = _local(valor)
    if valor.time() == time(0):
        return "—"
    return valor.strftime("%H:%M")


@register.filter
def unidades(n):
    return f"{n} unidad" if abs(n) == 1 else f"{n} unidades"


@register.filter
def dias(n):
    if n == 0:
        return "Hoy"
    if n == 1:
        return "Mañana"
    return f"En {n} días"


@register.simple_tag
def estado_badge(producto):
    e = producto.estado
    if e == "vencido":
        return mark_safe('<span class="badge rg-badge rg-badge-danger">'
                           '<i class="bi bi-lock" aria-hidden="true"></i> Vencido</span>')
    if e == "stock_bajo":
        return mark_safe('<span class="badge rg-badge rg-badge-warning">'
                           '<span class="rg-dot" aria-hidden="true"></span> Stock bajo</span>')
    return mark_safe('<span class="badge rg-badge rg-badge-success">Disponible</span>')


@register.simple_tag(takes_context=True)
def url_con(context, **cambios):
    """Conserva los filtros actuales del catálogo cambiando solo algunos parámetros."""
    params = context["request"].GET.copy()
    for clave, valor in cambios.items():
        if valor in (None, ""):
            params.pop(clave, None)
        else:
            params[clave] = valor
    if "pagina" not in cambios:
        params.pop("pagina", None)
    texto = params.urlencode()
    return f"?{texto}" if texto else "?"


@register.filter
def widget(campo):
    """Dibuja el control del formulario marcando el error al estilo del diseño."""
    clases = campo.field.widget.attrs.get("class", "")
    attrs = {}
    if campo.errors:
        clases += " is-invalid"
        attrs["aria-invalid"] = "true"
        attrs["aria-describedby"] = f"{campo.auto_id}_error"
    if clases:
        attrs["class"] = clases.strip()
    return campo.as_widget(attrs=attrs)


@register.filter
def absoluto(n):
    return abs(n)
