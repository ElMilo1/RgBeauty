from django import forms

from .models import AuditoriaEdicion, Producto, Usuario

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


class EditarProductoForm(forms.Form):
    nombre = ProductoForm.base_fields["nombre"]
    marca = ProductoForm.base_fields["marca"]
    descripcion = ProductoForm.base_fields["descripcion"]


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
