from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import exportar, servicios
from .forms import (
    AccesoForm, AjusteForm, EditarProductoForm, FiltroAuditoriaForm, ProductoForm, UsuarioForm,
)
from .models import Producto, Usuario
from .sesion import (
    acceso_bloqueado, autenticar, limpiar_fallos, registrar_fallo, cerrar_sesion, iniciar_sesion, requiere_admin, requiere_sesion,
    usuario_actual,
)


# --- Acceso -----------------------------------------------------------------
def acceso(request):
    if usuario_actual(request):
        return redirect("inventario:resumen")
    siguiente = request.GET.get("siguiente") or request.POST.get("siguiente") or ""
    form = AccesoForm(request.POST or None)
    error = None
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        if acceso_bloqueado(request, email):
            minutos = settings.RG_BLOQUEO_SEGUNDOS // 60
            error = (f"Hubo demasiados intentos fallidos con este correo. Espera {minutos} minutos "
                     "o pide a la administración que revise tu cuenta.")
        else:
            usuario = autenticar(email, form.cleaned_data["password"])
            if usuario:
                limpiar_fallos(request, email)
                iniciar_sesion(request, usuario, form.cleaned_data["recordar"])
                if not url_has_allowed_host_and_scheme(siguiente, {request.get_host()}):
                    siguiente = ""
                return redirect(siguiente or "inventario:resumen")
            registrar_fallo(request, email)
            error = "El correo o la contraseña no coinciden. Revisa los datos e intenta de nuevo."
    return render(request, "inventario/acceso.html",
                  {"form": form, "error": error, "siguiente": siguiente})


@require_POST
def salir(request):
    cerrar_sesion(request)
    messages.success(request, "Cerraste sesión. ¡Hasta pronto!")
    return redirect("inventario:acceso")


# --- Resumen ----------------------------------------------------------------
@requiere_sesion
def resumen(request):
    servicios.sincronizar_bloqueos()
    productos = Producto.objects.all()
    vencidos = list(productos.vencidos().order_by("fecha_vencimiento"))
    bajos = list(productos.stock_bajo().order_by("stock_actual"))
    por_vencer = list(productos.por_vencer().order_by("fecha_vencimiento"))

    notificaciones = (
        [{"tipo": "vencido", "p": p} for p in vencidos]
        + [{"tipo": "stock_bajo", "p": p} for p in bajos]
        + [{"tipo": "por_vencer", "p": p} for p in por_vencer]
    )
    unidades_total = productos.aggregate(t=Sum("stock_actual"))["t"] or 0
    unidades_vencidas = sum(p.stock_actual for p in vencidos)
    unidades_vigentes = unidades_total - unidades_vencidas
    total = productos.count()

    return render(request, "inventario/resumen.html", {
        "seccion": "resumen",
        "total": total,
        "n_vigentes": total - len(vencidos),
        "n_vencidos": len(vencidos),
        "n_bajos": len(bajos),
        "notificaciones": notificaciones,
        "n_productos_atencion": len({n["p"].id for n in notificaciones}),
        "unidades_total": unidades_total,
        "unidades_vigentes": unidades_vigentes,
        "unidades_vencidas": unidades_vencidas,
        "pct_vigentes": round(unidades_vigentes * 100 / unidades_total) if unidades_total else 0,
        "ahora": timezone.localtime(),
    })


# --- Catálogo ---------------------------------------------------------------
@requiere_sesion
def catalogo(request):
    servicios.sincronizar_bloqueos()
    base = Producto.objects.all()
    q = request.GET.get("q", "").strip()
    marca = request.GET.get("marca", "")
    estado = request.GET.get("estado", "todos")

    filtrados = base
    if q:
        filtro = Q(nombre__icontains=q) | Q(marca__icontains=q)
        codigo = q.upper().removeprefix("RG-").removeprefix("RG")
        if codigo.isdigit():
            filtro |= Q(id=int(codigo))
        filtrados = filtrados.filter(filtro)
    if marca:
        filtrados = filtrados.filter(marca=marca)

    conteos = {
        "todos": filtrados.count(),
        "stock_bajo": filtrados.stock_bajo().count(),
        "vencidos": filtrados.vencidos().count(),
    }
    if estado == "stock_bajo":
        filtrados = filtrados.stock_bajo()
    elif estado == "vencidos":
        filtrados = filtrados.vencidos()
    else:
        estado = "todos"

    pagina = Paginator(filtrados.order_by("id"), settings.RG_POR_PAGINA).get_page(
        request.GET.get("pagina")
    )
    vencidos_total = base.vencidos().count()
    return render(request, "inventario/catalogo.html", {
        "seccion": "catalogo",
        "pagina": pagina,
        "q": q, "marca": marca, "estado": estado, "conteos": conteos,
        "marcas": base.order_by("marca").values_list("marca", flat=True).distinct(),
        "total_productos": base.count(),
        "total_unidades": base.aggregate(t=Sum("stock_actual"))["t"] or 0,
        "vencidos_total": vencidos_total,
        "hoy": timezone.localdate(),
        "filtros": [("todos", "Todos"), ("stock_bajo", "Stock bajo"), ("vencidos", "Vencidos")],
    })


def resumen_errores(form):
    """Texto del aviso superior: "Falta la Fecha de Vencimiento. Revisa el campo marcado..."."""
    if not form.errors:
        return ""
    campos = [n for n in form.errors if n in form.fields]
    if len(campos) == 1:
        nombre = campos[0]
        etiqueta = form.fields[nombre].label
        if form.has_error(nombre, "required"):
            articulo = "la" if etiqueta.lower().startswith(("fecha", "marca", "descripci", "cantidad")) else "el"
            return f"Falta {articulo} {etiqueta}. Revisa el campo marcado para continuar."
        return f"Revisa el campo {etiqueta}: {form.errors[nombre][0]}"
    return f"Hay {len(campos)} campos por revisar. Corrige los campos marcados para continuar."


# --- Registrar producto -----------------------------------------------------
@requiere_sesion
def registrar(request):
    form = ProductoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        producto = servicios.agregar_producto(
            d["nombre"], d["marca"], d["descripcion"], d["stock"],
            d["fecha_vencimiento"], request.usuario,
            fecha_compra=d["fecha_compra"], fecha_elaboracion=d.get("fecha_elaboracion"),
        )
        if producto.vencido:
            messages.warning(
                request,
                f"{producto.nombre} quedó registrado, pero bloqueado: su fecha de vencimiento ya pasó.",
            )
        else:
            messages.success(request, f"{producto.nombre} se registró con {producto.stock_actual} unidades.")
        return redirect("inventario:catalogo")
    return render(request, "inventario/producto_form.html", {
        "seccion": "catalogo",
        "form": form,
        "modo": "registrar",
        "resumen_errores": resumen_errores(form),
        "total_productos": Producto.objects.count(),
        "marcas": Producto.objects.order_by("marca").values_list("marca", flat=True).distinct(),
    })


# --- Editar / eliminar (funciones de crud.py) -------------------------------
@requiere_sesion
def editar(request, pk):
    producto = get_object_or_404(Producto, pk=pk)
    inicial = {"nombre": producto.nombre, "marca": producto.marca,
               "descripcion": producto.descripcion}
    form = EditarProductoForm(request.POST or None, initial=inicial, producto=producto)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        servicios.editar_producto(producto, d["nombre"], d["marca"], d["descripcion"],
                                  request.usuario, fecha_compra=d.get("fecha_compra"),
                                  fecha_elaboracion=d.get("fecha_elaboracion"))
        messages.success(request, f"Se guardaron los cambios de {producto.nombre}.")
        return redirect("inventario:catalogo")
    return render(request, "inventario/producto_form.html", {
        "seccion": "catalogo",
        "form": form,
        "modo": "editar",
        "resumen_errores": resumen_errores(form),
        "producto": producto,
        "marcas": Producto.objects.order_by("marca").values_list("marca", flat=True).distinct(),
    })


@require_POST
@requiere_admin
def eliminar(request, pk):
    producto = get_object_or_404(Producto, pk=pk)
    nombre = producto.nombre
    servicios.eliminar_producto(producto, request.usuario)
    messages.success(request, f"{nombre} se eliminó del inventario. Su historial sigue completo en Auditoría.")
    return redirect("inventario:catalogo")


# --- Ajuste de stock --------------------------------------------------------
@requiere_sesion
def ajuste(request):
    servicios.sincronizar_bloqueos()
    seleccionado = None
    pid = request.POST.get("producto") or request.GET.get("producto")
    if pid and str(pid).isdigit():
        seleccionado = Producto.objects.filter(pk=pid).first()

    if request.method == "POST":
        form = AjusteForm(request.POST)
        if form.is_valid():
            try:
                producto = servicios.ajustar_stock(
                    form.cleaned_data["producto"].id, form.variacion,
                    form.cleaned_data["motivo"], request.usuario,
                )
            except servicios.AjusteNoPermitido as e:
                form.add_error(None, str(e))
            else:
                signo = "+" if form.variacion > 0 else "−"
                messages.success(
                    request,
                    f"Ajuste confirmado: {signo}{abs(form.variacion)} en {producto.nombre}. "
                    f"Stock actual: {producto.stock_actual} unidades.",
                )
                return redirect(f"{reverse('inventario:ajuste')}?producto={producto.id}")
    else:
        inicial = {"tipo": "sumar"}
        if seleccionado and not seleccionado.vencido:
            inicial["producto"] = seleccionado
        form = AjusteForm(initial=inicial)

    if seleccionado and seleccionado.vencido:
        messages.error(request, f"{seleccionado.nombre} está vencido: no admite ajustes de stock.")
        seleccionado = None

    return render(request, "inventario/ajuste.html", {
        "seccion": "ajuste",
        "form": form,
        "seleccionado": seleccionado,
        "movimientos": servicios.movimientos_de(seleccionado) if seleccionado else [],
        "vencidos": Producto.objects.vencidos().order_by("nombre"),
        "productos_js": [
            {"id": p.id, "stock": p.stock_actual, "bajo": p.stock_bajo,
             "vence": p.fecha_vencimiento.isoformat()}
            for p in Producto.objects.vigentes()
        ],
        "stock_critico": settings.RG_STOCK_CRITICO,
    })


# --- Auditoría ----------------------------------------------------------------
def _auditoria_filtrada(request, tipo=None):
    """Historial con los filtros de la URL. tipo fuerza entradas o salidas (guía de salida)."""
    filtros = FiltroAuditoriaForm(request.GET or None)
    criterios = filtros.criterios()
    if tipo is not None:
        criterios["tipo"] = tipo
    cambios = servicios.filtrar_cambios(servicios.historial_auditoria(), **criterios)
    return filtros, cambios


@requiere_sesion
def auditoria(request):
    filtros, cambios = _auditoria_filtrada(request)
    pagina = Paginator(cambios, 20).get_page(request.GET.get("pagina"))
    consulta = request.GET.copy()
    consulta.pop("pagina", None)
    return render(request, "inventario/auditoria.html", {
        "seccion": "auditoria",
        "pagina": pagina,
        "filtros": filtros,
        "hay_filtros": any(v for k, v in consulta.items()),
        "consulta": consulta.urlencode(),
    })


@requiere_sesion
def auditoria_excel(request):
    filtros, cambios = _auditoria_filtrada(request)
    elegido = filtros.criterios().get("producto")
    productos = [elegido] if elegido else list(Producto.todos.order_by("id"))
    contenido = exportar.libro_auditoria(cambios, filtros.descripcion(), request.usuario, productos)
    nombre = f"auditoria_rgbeauty_{timezone.localtime():%Y%m%d_%H%M}.xlsx"
    respuesta = HttpResponse(
        contenido,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


@requiere_sesion
def guia_salida(request):
    """Documento imprimible con las salidas de stock (uso interno y pérdidas) del período."""
    filtros, salidas = _auditoria_filtrada(request, tipo="salidas")
    salidas.sort(key=lambda c: c.fecha)  # en una guía se leen en orden cronológico
    emitida = timezone.localtime()
    por_motivo = {}
    for c in salidas:
        por_motivo[c.motivo] = por_motivo.get(c.motivo, 0) - c.variacion
    return render(request, "inventario/guia_salida.html", {
        "salidas": salidas,
        "folio": f"GS-{emitida:%Y%m%d-%H%M%S}",
        "emitida": emitida,
        "periodo": filtros.descripcion(tipo=""),
        "total_unidades": sum(-c.variacion for c in salidas),
        "por_motivo": sorted(por_motivo.items()),
        "volver": reverse("inventario:auditoria") + (f"?{request.GET.urlencode()}" if request.GET else ""),
    })


# --- Usuarios (Registrar Usuario de app.py) ---------------------------------
@requiere_admin
def usuarios(request):
    form = UsuarioForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        nuevo = servicios.agregar_usuario(d["nombre"], d["email"], d["password"], d["rol"])
        messages.success(request, f"Se creó la cuenta de {nuevo.nombre}. La contraseña se guardó cifrada.")
        return redirect("inventario:usuarios")
    return render(request, "inventario/usuarios.html", {
        "seccion": "usuarios",
        "form": form,
        "lista": Usuario.objects.all(),
    })
