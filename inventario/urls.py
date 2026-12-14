from django.urls import path

from . import views

app_name = "inventario"

urlpatterns = [
    path("", views.resumen, name="resumen"),
    path("acceso/", views.acceso, name="acceso"),
    path("salir/", views.salir, name="salir"),
    path("catalogo/", views.catalogo, name="catalogo"),
    path("productos/nuevo/", views.registrar, name="registrar"),
    path("productos/<int:pk>/editar/", views.editar, name="editar"),
    path("productos/<int:pk>/eliminar/", views.eliminar, name="eliminar"),
    path("ajuste/", views.ajuste, name="ajuste"),
    path("auditoria/", views.auditoria, name="auditoria"),
    path("auditoria/excel/", views.auditoria_excel, name="auditoria_excel"),
    path("auditoria/guia-salida/", views.guia_salida, name="guia_salida"),
    path("usuarios/", views.usuarios, name="usuarios"),
]
