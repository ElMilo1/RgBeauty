from django import forms

from .models import AuditoriaEdicion, Producto, Usuario, hoy

CONTROL = "form-control"


class AccesoForm(forms.Form):
    email = forms.EmailField(
        label="Correo electrónico",
        error_messages={"required": "Ingresa tu correo.", "invalid": "Ingresa un correo válido."},
        widget=forms.EmailInput(attrs={
            "class": CONTROL, "placeholder": "nombre@rgbeauty.com", "autocomplete": "email",
            "autofocus": True,
        }),
    )
    password = forms.CharField(
        label="Contraseña",
        error_messages={"required": "Ingresa tu contraseña."},
        widget=forms.PasswordInput(attrs={
            "class": CONTROL, "placeholder": "Tu contraseña", "autocomplete": "current-password",
        }),
    )
    recordar = forms.BooleanField(label="Recordarme", required=False, initial=True)


class ProductoForm(forms.Form):
    nombre = forms.CharField(
        label="Nombre de producto", max_length=45,
        error_messages={"required": "El nombre es obligatorio.",
                        "max_length": "Usa como máximo 45 caracteres."},
        widget=forms.TextInput(attrs={"class": CONTROL, "placeholder": "Ej: Crema de manos"}),
    )
    marca = forms.CharField(
        label="Marca", max_length=45,
        error_messages={"required": "La marca es obligatoria.",
                        "max_length": "Usa como máximo 45 caracteres."},
        widget=forms.TextInput(attrs={"class": CONTROL, "placeholder": "Ej: Essenza",
                                      "list": "marcas"}),
    )
    descripcion = forms.CharField(
        label="Descripción",
        error_messages={"required": "La descripción es obligatoria."},
        widget=forms.Textarea(attrs={"class": CONTROL, "rows": 3,
                                     "placeholder": "Uso, presentación o detalles del producto"}),
    )
    stock = forms.IntegerField(
        label="Cantidad inicial", min_value=0,
        error_messages={"required": "Indica la cantidad inicial.",
                        "min_value": "La cantidad no puede ser negativa.",
                        "invalid": "Ingresa un número entero."},
        widget=forms.NumberInput(attrs={"class": CONTROL, "min": 0, "step": 1}),
    )
    fecha_vencimiento = forms.DateField(
        label="Fecha de Vencimiento",
        error_messages={
            "required": "La Fecha de Vencimiento es obligatoria. Selecciona una fecha para continuar.",
            "invalid": "Ingresa una fecha válida.",
        },
        widget=forms.DateInput(attrs={"class": CONTROL, "type": "date"}, format="%Y-%m-%d"),
    )
    fecha_compra = forms.DateField(
        label="Fecha de compra",
        error_messages={"required": "La fecha de compra es obligatoria.",
                        "invalid": "Ingresa una fecha válida."},
        widget=forms.DateInput(attrs={"class": CONTROL, "type": "date"}, format="%Y-%m-%d"),
    )
    fecha_elaboracion = forms.DateField(
        label="Fecha de elaboración", required=False,
        error_messages={"invalid": "Ingresa una fecha válida."},
        widget=forms.DateInput(attrs={"class": CONTROL, "type": "date"}, format="%Y-%m-%d"),
    )

    def clean(self):
        datos = super().clean()
        validar_fechas(self, datos.get("fecha_elaboracion"), datos.get("fecha_compra"),
                       datos.get("fecha_vencimiento"))
        return datos


def validar_fechas(form, elaboracion, compra, vencimiento):
    """Orden lógico: elaboración <= compra <= hoy, y elaboración antes del vencimiento."""
    if compra and compra > hoy():
        form.add_error("fecha_compra", "La fecha de compra no puede ser posterior a hoy.")
    if elaboracion and elaboracion > hoy():
        form.add_error("fecha_elaboracion", "La fecha de elaboración no puede ser posterior a hoy.")
    elif elaboracion and compra and elaboracion > compra:
        form.add_error("fecha_elaboracion", "La fecha de elaboración no puede ser posterior a la de compra.")
    elif elaboracion and vencimiento and elaboracion >= vencimiento:
        form.add_error("fecha_elaboracion", "La fecha de elaboración debe ser anterior al vencimiento.")


class EditarProductoForm(forms.Form):
    """
    Datos editables. Las fechas de compra y de elaboración solo se pueden completar
    si el producto aún no las tiene (productos registrados antes de agregarlas):
    una vez guardadas quedan fijas, igual que la fecha de vencimiento.
    """
    nombre = ProductoForm.base_fields["nombre"]
    marca = ProductoForm.base_fields["marca"]
    descripcion = ProductoForm.base_fields["descripcion"]
    fecha_compra = forms.DateField(
        label="Fecha de compra", required=False,
        error_messages={"invalid": "Ingresa una fecha válida."},
        widget=forms.DateInput(attrs={"class": CONTROL, "type": "date"}, format="%Y-%m-%d"),
    )
    fecha_elaboracion = ProductoForm.base_fields["fecha_elaboracion"]

    def __init__(self, *args, producto=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.producto = producto
        for nombre in ("fecha_compra", "fecha_elaboracion"):
            if producto is not None and getattr(producto, nombre):
                self.fields[nombre].disabled = True
                self.fields[nombre].initial = getattr(producto, nombre)

    def clean(self):
        datos = super().clean()
        if self.producto is not None:
            validar_fechas(self, datos.get("fecha_elaboracion"), datos.get("fecha_compra"),
                           self.producto.fecha_vencimiento)
        return datos


class AjusteForm(forms.Form):
    TIPOS = [("sumar", "Sumar"), ("restar", "Restar")]

    producto = forms.ModelChoiceField(
        label="Producto", queryset=Producto.objects.vigentes(),
        error_messages={"required": "Selecciona un producto.",
                        "invalid_choice": "Ese producto no admite ajustes."},
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    tipo = forms.ChoiceField(
        label="Tipo de ajuste", choices=TIPOS, widget=forms.RadioSelect,
        error_messages={"required": "Indica si vas a sumar o restar."},
    )
    cantidad = forms.IntegerField(
        label="Cantidad", min_value=1,
        error_messages={"required": "Indica la cantidad.",
                        "min_value": "La cantidad debe ser al menos 1.",
                        "invalid": "Ingresa un número entero."},
        widget=forms.NumberInput(attrs={"class": CONTROL, "min": 1, "step": 1}),
    )
    motivo = forms.ChoiceField(
        label="Motivo", choices=[(m, m) for m in AuditoriaEdicion.MOTIVOS],
        widget=forms.RadioSelect,
        error_messages={"required": "El motivo es obligatorio y quedará en la auditoría."},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["producto"].queryset = Producto.objects.vigentes().order_by("nombre")
        self.fields["producto"].label_from_instance = lambda p: f"{p.nombre} · {p.marca}"
        self.fields["producto"].empty_label = "Selecciona un producto"

    def clean(self):
        datos = super().clean()
        producto, tipo, cantidad = datos.get("producto"), datos.get("tipo"), datos.get("cantidad")
        if producto and tipo == "restar" and cantidad and cantidad > producto.stock_actual:
            self.add_error(
                "cantidad",
                f"Solo hay {producto.stock_actual} unidades disponibles para restar.",
            )
        return datos

    @property
    def variacion(self):
        c = self.cleaned_data["cantidad"]
        return c if self.cleaned_data["tipo"] == "sumar" else -c


class FiltroAuditoriaForm(forms.Form):
    """Filtros de la pantalla Auditoría. Se usan también al exportar y en la guía de salida."""
    TIPOS = [("", "Todos"), ("entradas", "Entradas"), ("salidas", "Salidas")]

    desde = forms.DateField(
        label="Desde", required=False, error_messages={"invalid": "Fecha no válida."},
        widget=forms.DateInput(attrs={"class": CONTROL, "type": "date"}, format="%Y-%m-%d"))
    hasta = forms.DateField(
        label="Hasta", required=False, error_messages={"invalid": "Fecha no válida."},
        widget=forms.DateInput(attrs={"class": CONTROL, "type": "date"}, format="%Y-%m-%d"))
    tipo = forms.ChoiceField(label="Movimiento", choices=TIPOS, required=False,
                             widget=forms.Select(attrs={"class": "form-select"}))
    producto = forms.ModelChoiceField(
        label="Producto", queryset=Producto.objects.none(), required=False, empty_label="Todos",
        widget=forms.Select(attrs={"class": "form-select"}))
    usuario = forms.ModelChoiceField(
        label="Usuario", queryset=Usuario.objects.none(), required=False, empty_label="Todos",
        widget=forms.Select(attrs={"class": "form-select"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Incluye los eliminados: su historial se sigue pudiendo consultar
        self.fields["producto"].queryset = Producto.todos.order_by("nombre")
        self.fields["producto"].label_from_instance = (
            lambda p: f"{p.nombre} · {p.codigo}" + (" (eliminado)" if p.eliminado else ""))
        self.fields["usuario"].queryset = Usuario.objects.order_by("nombre")

    def clean(self):
        datos = super().clean()
        if datos.get("desde") and datos.get("hasta") and datos["desde"] > datos["hasta"]:
            self.add_error("hasta", "La fecha final debe ser igual o posterior a la inicial.")
        return datos

    def criterios(self):
        """Filtros válidos, listos para servicios.filtrar_cambios."""
        if not self.is_valid():
            return {}
        d = self.cleaned_data
        return {"desde": d.get("desde"), "hasta": d.get("hasta"), "tipo": d.get("tipo") or "",
                "producto": d.get("producto"), "usuario": d.get("usuario")}

    def descripcion(self, tipo=None):
        """Texto legible de los filtros, para el Excel y la guía."""
        c = self.criterios()
        partes = []
        desde, hasta = c.get("desde"), c.get("hasta")
        if desde and hasta:
            partes.append(f"del {desde:%d-%m-%Y} al {hasta:%d-%m-%Y}")
        elif desde:
            partes.append(f"desde el {desde:%d-%m-%Y}")
        elif hasta:
            partes.append(f"hasta el {hasta:%d-%m-%Y}")
        tipo = tipo if tipo is not None else c.get("tipo")
        if tipo:
            partes.append("solo " + tipo)
        if c.get("producto"):
            partes.append(f"producto {c['producto'].nombre} ({c['producto'].codigo})")
        if c.get("usuario"):
            partes.append(f"usuario {c['usuario'].nombre}")
        return ", ".join(partes) if partes else "todos los movimientos"


class UsuarioForm(forms.Form):
    nombre = forms.CharField(
        label="Nombre", max_length=120,
        error_messages={"required": "El nombre es obligatorio."},
        widget=forms.TextInput(attrs={"class": CONTROL, "placeholder": "Nombre y apellido"}),
    )
    email = forms.EmailField(
        label="Correo electrónico",
        error_messages={"required": "El correo es obligatorio.", "invalid": "Ingresa un correo válido."},
        widget=forms.EmailInput(attrs={"class": CONTROL, "placeholder": "nombre@rgbeauty.com"}),
    )
    password = forms.CharField(
        label="Contraseña", min_length=8,
        error_messages={"required": "La contraseña es obligatoria.",
                        "min_length": "Usa al menos 8 caracteres."},
        widget=forms.PasswordInput(attrs={"class": CONTROL, "autocomplete": "new-password"}),
    )
    rol = forms.ChoiceField(
        label="Rol", choices=Usuario.ROLES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if any(u.email.strip().lower() == email for u in Usuario.objects.all()):
            raise forms.ValidationError("Ya existe un usuario con ese correo.")
        return email
