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
    path("usuarios/", views.usuarios, name="usuarios"),
]
