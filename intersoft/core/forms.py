"""Formularios del panel: negocio, perfil, clientes, categorías, productos (con fotos), facturas y movimientos."""
from decimal import Decimal

from django import forms
from django.core.files.uploadedfile import UploadedFile

from . import limites
from .medidas import UnidadContenido, UnidadPeso, a_gramos, peso_para_mostrar
from .models import (
    FOTOS_EXTRA_MAXIMO, Bodega, Categoria, Cliente, Empresa, FotoProducto, MovimientoInventario, Producto, Usuario,
)
from .validadores import (
    validar_codigo,
    validar_direccion,
    numero_base_nit,
    validar_documento,
    validar_nombre_completo,
    validar_nombre_negocio,
    validar_nombre_persona,
    validar_url_segura,
)

IMAGEN_TAMANO_MAXIMO = 5 * 1024 * 1024  # 5 MB


class ClienteForm(forms.ModelForm):
    """Formulario de cliente. Campos: tipo_documento, numero_documento, nombre, email, telefono, direccion,
    autoriza_datos (prueba de la autorización del cliente, Ley 1581)."""
    class Meta:
        model = Cliente
        # "empresa" NO está en la lista: la asigna el servidor (TenantMixin.form_valid)
        fields = ["tipo_documento", "numero_documento", "nombre", "email", "telefono", "direccion", "autoriza_datos"]
        labels = {
            "tipo_documento": "Tipo de documento",
            "numero_documento": "Número de documento",
            "email": "Correo electrónico",
            "telefono": "Teléfono",
            "direccion": "Dirección",
        }

    def __init__(self, *args, empresa=None, **kwargs):
        """Configura validadores de documento y teléfono y guarda la empresa para validar duplicados."""
        # La vista nos pasa la empresa activa para poder validar duplicados
        from django.core.validators import RegexValidator

        super().__init__(*args, **kwargs)
        self.empresa = empresa
        # Opción vacía en español
        self.fields["tipo_documento"].choices = [("", "Selecciona el tipo")] + list(
            Cliente.TipoDocumento.choices
        )
        self.fields["numero_documento"].validators.append(
            RegexValidator(
                r"^[0-9A-Za-z.\s-]+$",
                "Escribe solo números, letras, puntos, espacios o guiones.",
            )
        )
        self.fields["telefono"].validators.append(
            RegexValidator(
                r"^\+?[0-9\s-]{7,20}$",
                "Escribe un teléfono válido (7 a 20 caracteres: números, espacios, guion o + al inicio).",
            )
        )
        self.fields["telefono"].widget.attrs.update({"inputmode": "tel", "placeholder": "Ej.: 300 123 4567"})

    def clean_nombre(self):
        """Con NIT es una empresa (nombre_negocio, 2 a 50); con CC, CE o pasaporte es una persona
        (nombre_completo, 5 a 60). tipo_documento va antes en el formulario, así que ya está en cleaned_data."""
        if self.cleaned_data.get("tipo_documento") == Cliente.TipoDocumento.NIT:
            return validar_nombre_negocio(self.cleaned_data["nombre"])
        return validar_nombre_completo(self.cleaned_data["nombre"])

    def clean_direccion(self):
        """Valida la dirección del cliente si se ingresa."""
        return validar_direccion(self.cleaned_data.get("direccion"))

    def clean_numero_documento(self):
        """Normaliza el número de documento eliminando puntos y espacios."""
        # clean_<campo> valida UN campo. Normalizamos: "1.020.304 050" -> "1020304050"
        numero = self.cleaned_data["numero_documento"]
        return numero.replace(".", "").replace(" ", "")

    def clean(self):
        """Valida el formato del documento según su tipo y verifica unicidad dentro de la empresa."""
        # clean() valida VARIOS campos juntos (tipo + número)
        datos = super().clean()
        tipo = datos.get("tipo_documento")
        numero = datos.get("numero_documento")

        if tipo and numero:
            try:
                numero = validar_documento(tipo, numero)
                datos["numero_documento"] = numero
            except forms.ValidationError as exc:
                self.add_error("numero_documento", exc)
                return datos

        # Comprueba duplicados por tipo y número (para NIT compara también ignorando el guion del DV)
        if tipo and numero and self.empresa:
            qs = Cliente.objects.filter(empresa=self.empresa, tipo_documento=tipo).exclude(pk=self.instance.pk)
            existe = qs.filter(numero_documento=numero).exists()
            if not existe and tipo == Cliente.TipoDocumento.NIT:
                # El NIT se guarda con dígito («900123456-8»), pero puede haber clientes antiguos sin él
                # («900123456») o escritos todo junto («9001234568»): se comparan por número base
                base = numero_base_nit(numero)
                existe = any(
                    base in (numero_base_nit(doc), (doc or "").replace("-", ""))
                    for doc in qs.values_list("numero_documento", flat=True)
                )
            if existe:
                self.add_error("numero_documento", "Ya existe un cliente con este documento en tu empresa.")
        return datos

    def save(self, commit=True):
        """Guarda la fecha en que se registró la autorización del cliente (o la borra si se desmarca)."""
        from django.utils import timezone

        cliente = self.instance
        if cliente.autoriza_datos and not cliente.autoriza_datos_en:
            cliente.autoriza_datos_en = timezone.now()
        elif not cliente.autoriza_datos:
            cliente.autoriza_datos_en = None
        return super().save(commit=commit)


# ---------------------------------------------------------------
# Facturación: un formulario para el encabezado + un FORMSET para las líneas
# ---------------------------------------------------------------
class FacturaForm(forms.Form):
    """Encabezado de la factura. Es forms.Form (no ModelForm): no guarda nada solo."""

    cliente = forms.ModelChoiceField(
        queryset=Cliente.objects.none(),   # vacío aquí; se llena en __init__ con la empresa
        label="Cliente",
        empty_label="Selecciona el cliente",
    )

    def __init__(self, *args, empresa, **kwargs):
        """Carga únicamente los clientes activos pertenecientes a la empresa activa."""
        super().__init__(*args, **kwargs)
        # Solo clientes de la empresa activa: un id de otra empresa será "opción no válida"
        self.fields["cliente"].queryset = (
            Cliente.objects.de_empresa(empresa).filter(activo=True).order_by("nombre")
        )


class LineaFacturaForm(forms.Form):
    """Una fila de la factura: producto + cantidad."""

    producto = forms.ModelChoiceField(
        queryset=Producto.objects.none(),
        label="Producto",
        empty_label="—",
        widget=forms.Select(attrs={"aria-label": "Producto"}),
    )
    cantidad = forms.IntegerField(
        min_value=1,
        max_value=limites.CANTIDAD_MAXIMA,
        label="Cantidad",
        widget=forms.NumberInput(attrs={"aria-label": "Cantidad"}),
    )

    def __init__(self, *args, empresa, **kwargs):
        """Limita los productos disponibles a la empresa activa y personaliza la etiqueta con stock."""
        super().__init__(*args, **kwargs)
        self.fields["producto"].queryset = (
            Producto.objects.de_empresa(empresa).filter(activo=True).order_by("nombre")
        )
        # Cómo se ve cada opción del <select>
        self.fields["producto"].label_from_instance = (
            lambda p: f"{p.codigo} · {p.nombre} (stock: {p.stock})"
        )


class BaseLineasFormSet(forms.BaseFormSet):
    """Validaciones que miran TODAS las filas juntas."""

    def clean(self):
        """Impide repetir el mismo producto en más de una línea de la factura."""
        super().clean()
        if any(self.errors):          # si alguna fila ya tiene errores, no seguimos
            return
        vistos = set()
        for form in self.forms:
            producto = form.cleaned_data.get("producto")
            if producto is None:      # fila vacía: se ignora
                continue
            if producto.pk in vistos:
                raise forms.ValidationError(
                    "Cada producto solo puede aparecer una vez. Suma las cantidades en una sola línea."
                )
            vistos.add(producto.pk)


# 5 filas: 1 obligatoria (min_num) + 4 opcionales (extra)
LineasFacturaFormSet = forms.formset_factory(
    LineaFacturaForm,
    formset=BaseLineasFormSet,
    extra=4,
    min_num=1,
    validate_min=True,
)


# ---------------------------------------------------------------
# Inventario: Categorías y Productos
# ---------------------------------------------------------------
class CategoriaForm(forms.ModelForm):
    """Formulario de categoría. Campos: nombre."""
    class Meta:
        model = Categoria
        fields = ["nombre"]
        labels = {"nombre": "Nombre de la categoría"}

    def __init__(self, *args, empresa=None, **kwargs):
        """Almacena la empresa activa para validar nombres de categoría duplicados."""
        super().__init__(*args, **kwargs)
        self.empresa = empresa

    def clean_nombre(self):
        """Valida formato y unicidad del nombre de categoría dentro de la empresa."""
        nombre = validar_nombre_negocio(self.cleaned_data["nombre"])
        if not nombre:
            raise forms.ValidationError("El nombre de la categoría no puede estar vacío.")
        if self.empresa is not None:
            existe = (
                Categoria.objects.filter(empresa=self.empresa, nombre__iexact=nombre)
                .exclude(pk=self.instance.pk)
                .exists()
            )
            if existe:
                raise forms.ValidationError("Ya existe una categoría con este nombre en tu empresa.")
        return nombre


class EntradaVariasFotos(forms.ClearableFileInput):
    """Campo de archivo que permite elegir varias fotos a la vez (galería del producto)."""
    allow_multiple_selected = True


class CampoVariasFotos(forms.ImageField):
    """Varias imágenes en un solo campo: cada una se valida como imagen real (Pillow)."""

    widget = EntradaVariasFotos(attrs={"accept": "image/jpeg,image/png,image/webp"})

    def clean(self, data, initial=None):
        """Valida cada archivo de la lista como imagen válida y controla el límite de 5 MB."""
        archivos = data if isinstance(data, (list, tuple)) else ([data] if data else [])
        limpios = []
        for archivo in archivos:
            limpio = super().clean(archivo, initial)
            if limpio.size > IMAGEN_TAMANO_MAXIMO:
                raise forms.ValidationError(f"«{limpio.name}» pesa más de 5 MB.")
            limpios.append(limpio)
        return limpios


class FotoParaQuitar(forms.ModelMultipleChoiceField):
    """Casillas para marcar las fotos de la galería que se quieren quitar del producto."""
    def label_from_instance(self, foto):
        """Devuelve la URL de la foto para renderizar su miniatura en la plantilla."""
        return foto.imagen.url  # la plantilla la muestra como miniatura


class ProductoForm(forms.ModelForm):
    """Formulario de producto. Campos: codigo, nombre, categoria, precio, iva_porcentaje, stock_minimo,
    peso_gramos, descripcion….
    """
    class Meta:
        model = Producto
        # "stock" NO está: el stock solo cambia con movimientos (kardex), nunca a mano
        fields = [
            "codigo", "nombre", "categoria", "precio", "precio_anterior", "iva_porcentaje",
            "stock_minimo", "contenido_cantidad", "contenido_unidad", "peso_gramos", "descripcion", "imagen",
            "publicado",
        ]
        labels = {
            "codigo": "Código",
            "categoria": "Categoría",
            "precio_anterior": "Precio anterior (opcional, para oferta)",
            "iva_porcentaje": "IVA (%)",
            "stock_minimo": "Stock mínimo",
            "contenido_cantidad": "Contenido (lo que trae el producto)",
            "contenido_unidad": "Unidad del contenido",
            "descripcion": "Descripción",
            "publicado": "Publicar en el marketplace",
        }
        help_texts = {
            "precio_anterior": "Si es mayor al precio actual, el marketplace mostrará el precio tachado y el % de descuento.",
            "contenido_cantidad": "Opcional. Es lo que el comprador ve junto al nombre: «Aceite · 1 L», «Arroz · 5 lb», "
                                  "«Huevos · 30 unidades». Solo informa; no cambia el precio ni el envío.",
            "contenido_unidad": "Unidades: para lo que se cuenta (huevos, tornillos, paquetes). Peso (g, kg, lb, oz): "
                                "para lo que se vende pesado. Volumen (ml, L, gal): para líquidos. Si eliges "
                                "unidad, escribe también el contenido.",
            "publicado": "Si lo marcas, cualquier persona podrá ver este producto en el catálogo.",
            "imagen": "JPG, PNG o WEBP, máximo 5 MB.",
        }
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 3})}

    # El peso se escribe en la unidad elegida y se guarda en gramos (Producto.peso_gramos)
    peso_gramos = forms.DecimalField(
        label="Peso para el envío (por unidad)", min_value=0, max_digits=12, decimal_places=3, required=False,
        help_text="Opcional. Cuánto pesa una unidad ya empacada: con esto se cobra el envío por kilo. Es distinto "
                  "del contenido: una botella de 1 L de aceite pesa cerca de 1 kg con el envase. Déjalo en 0 si no "
                  "envías el producto.",
    )
    peso_unidad = forms.ChoiceField(
        label="Unidad del peso para el envío", choices=UnidadPeso.choices, initial=UnidadPeso.GRAMO, required=False,
        help_text="En gramos escribe números enteros (850). En kilos, libras u onzas puedes usar decimales (1,5 kg). "
                  "Se convierte a gramos al guardar.",
    )

    # Campo EXTRA: no existe en el modelo. Solo se usa al crear.
    stock_inicial = forms.IntegerField(
        label="Stock inicial",
        min_value=0,
        max_value=limites.CANTIDAD_MAXIMA,
        initial=0,
        required=False,
        help_text="Unidades que tienes hoy. Se registra como una entrada en el kardex.",
    )

    fotos_extra = CampoVariasFotos(
        label="Más fotos (galería)",
        required=False,
        help_text=f"Hasta {FOTOS_EXTRA_MAXIMO} fotos más: otros ángulos, el corte, el empaque. JPG, PNG o WEBP de hasta 5 MB.",
    )
    quitar_fotos = FotoParaQuitar(
        label="Fotos de la galería",
        queryset=FotoProducto.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Marca las que quieras quitar.",
    )

    # Orden en que se muestran los campos
    field_order = [
        "codigo", "nombre", "categoria", "precio", "precio_anterior", "iva_porcentaje",
        "stock_inicial", "stock_minimo", "contenido_cantidad", "contenido_unidad", "peso_gramos", "peso_unidad",
        "descripcion", "imagen",
        "quitar_fotos", "fotos_extra", "publicado",
    ]

    def __init__(self, *args, empresa=None, **kwargs):
        """Configura límites numéricos, filtra categorías de la empresa y oculta stock inicial al editar."""
        super().__init__(*args, **kwargs)
        self.empresa = empresa
        self.fields["peso_gramos"].required = False
        self.fields["stock_minimo"].min_value = 0
        self.fields["stock_minimo"].widget.attrs["min"] = "0"
        self.fields["precio"].widget.attrs["min"] = "0"
        self.fields["precio_anterior"].required = False
        self.fields["precio_anterior"].widget.attrs["min"] = "0"
        self.fields["iva_porcentaje"].widget.attrs.update({"min": "0", "max": "100"})
        self.fields["peso_gramos"].widget.attrs.update({"min": "0", "step": "any"})
        self.fields["contenido_cantidad"].widget.attrs.update({"min": "0", "step": "any"})
        # Agrupadas por tipo para que se entienda cuál usar
        U = UnidadContenido
        self.fields["contenido_unidad"].choices = [
            ("", "Sin contenido"),
            ("Se cuenta", [(U.UNIDAD, U.UNIDAD.label)]),
            ("Peso", [(u, u.label) for u in (U.GRAMO, U.KILOGRAMO, U.LIBRA, U.ONZA)]),
            ("Volumen (líquidos)", [(u, u.label) for u in (U.MILILITRO, U.LITRO, U.GALON)]),
        ]
        # Al editar, el peso guardado en gramos se muestra en kilos si es un número exacto de kilos
        if not self.instance._state.adding and not self.is_bound:
            valor, unidad = peso_para_mostrar(self.instance.peso_gramos)
            self.initial["peso_gramos"] = valor
            self.initial["peso_unidad"] = unidad
        # Al EDITAR no se muestra: el stock de un producto existente solo cambia con movimientos.
        # _state.adding es True solo si el producto aún no está guardado en la base.
        if not self.instance._state.adding:
            del self.fields["stock_inicial"]
        # Solo categorías de la empresa activa
        self.fields["categoria"].queryset = (
            Categoria.objects.de_empresa(empresa).filter(activa=True).order_by("nombre")
        )
        self.fields["categoria"].empty_label = "Sin categoría"
        if self.instance._state.adding or not self.instance.fotos.exists():
            del self.fields["quitar_fotos"]
        else:
            self.fields["quitar_fotos"].queryset = self.instance.fotos.all()

    def clean(self):
        """Valida coherencia de precio de oferta y el límite máximo de fotos en galería."""
        datos = super().clean()
        precio = datos.get("precio")
        precio_anterior = datos.get("precio_anterior")
        if precio_anterior is not None and precio is not None and precio_anterior <= precio:
            self.add_error(
                "precio_anterior",
                "El precio anterior debe ser mayor que el precio actual para mostrar una oferta.",
            )
        # Calcula el total resultante de fotos extra tras restar las marcadas para eliminar
        actuales = 0 if self.instance._state.adding else self.instance.fotos.count()
        quitadas = len(datos.get("quitar_fotos") or [])
        nuevas = len(datos.get("fotos_extra") or [])
        if actuales - quitadas + nuevas > FOTOS_EXTRA_MAXIMO:
            self.add_error("fotos_extra", f"La galería admite hasta {FOTOS_EXTRA_MAXIMO} fotos además de la principal.")
        self._peso_en_gramos(datos)
        return datos

    def clean_stock_minimo(self):
        """Garantiza que el stock mínimo sea un entero no negativo (0 por defecto)."""
        valor = self.cleaned_data.get("stock_minimo")
        if valor is not None and valor < 0:
            raise forms.ValidationError("El stock mínimo no puede ser negativo.")
        return valor or 0

    def clean_peso_gramos(self):
        """Normaliza el peso vacío a 0 (en la unidad elegida; clean() lo pasa a gramos)."""
        return self.cleaned_data.get("peso_gramos") or Decimal("0")

    def _peso_en_gramos(self, datos):
        """Pasa el peso escrito en la unidad elegida a gramos enteros, o deja el error en el campo."""
        valor = datos.get("peso_gramos")
        if valor is None:
            return
        unidad = datos.get("peso_unidad") or UnidadPeso.GRAMO
        # Los gramos se guardan enteros; en kg, lb y oz sí caben decimales (1,5 kg = 1500 g)
        if unidad == UnidadPeso.GRAMO and valor != valor.to_integral_value():
            self.add_error("peso_gramos", "En gramos escribe un número entero, o elige kilos para usar decimales.")
            return
        gramos = a_gramos(valor, unidad)
        if gramos > limites.PESO_MAXIMO_GRAMOS:
            self.add_error(
                "peso_gramos",
                f"El peso por unidad no puede superar {limites.formato(limites.PESO_MAXIMO_GRAMOS // 1000)} kg.",
            )
            return
        datos["peso_gramos"] = gramos

    def clean_imagen(self):
        """Valida tamaño y firma binaria de la imagen principal, la sanitiza y limpia créditos si cambia."""
        from .archivos_seguros import sanitizar_imagen, validar_firma_archivo

        imagen = self.cleaned_data.get("imagen")
        if isinstance(imagen, UploadedFile):
            if imagen.size > IMAGEN_TAMANO_MAXIMO:
                raise forms.ValidationError("La imagen no puede pesar más de 5 MB.")
            validar_firma_archivo(imagen, permitir_pdf=False, max_bytes=IMAGEN_TAMANO_MAXIMO)
            imagen = sanitizar_imagen(imagen)
        # False = el usuario marcó "limpiar". Si la foto cambia, el crédito de la anterior ya no aplica
        if imagen is False or isinstance(imagen, UploadedFile):
            self.instance.imagen_credito = ""
            self.instance.imagen_fuente = ""
        return imagen

    def clean_codigo(self):
        """Normaliza el SKU y valida que no esté duplicado dentro de la empresa."""
        # Normalizamos: " p-001 " -> "P-001", validamos formato SKU y unicidad en la empresa
        codigo = validar_codigo(self.cleaned_data["codigo"], ejemplo="P-001")
        existe = (
            Producto.objects
            .filter(empresa=self.empresa, codigo=codigo)
            .exclude(pk=self.instance.pk)
            .exists()
        )
        if existe:
            raise forms.ValidationError("Ya existe un producto con este código en tu empresa.")
        return codigo


class DatosNegocioForm(forms.ModelForm):
    """Datos legales, identidad pública y logística que ve el comprador. El nombre y el NIT no se cambian desde aquí."""

    quitar_logo = forms.BooleanField(required=False, label="Quitar logo actual")

    class Meta:
        model = Empresa
        fields = [
            "logo",
            "direccion",
            "telefono",
            "email",
            "sitio_web",
            "descripcion",
            "tarifa_envio_base",
            "tarifa_envio_por_kg",
            "envio_gratis_desde",
        ]
        labels = {
            "logo": "Logo del negocio",
            "direccion": "Dirección de notificaciones",
            "telefono": "Teléfono",
            "email": "Correo del negocio",
            "sitio_web": "Sitio web o red social",
            "descripcion": "Descripción pública del negocio",
            "tarifa_envio_base": "Tarifa base de envío ($)",
            "tarifa_envio_por_kg": "Recargo por kilogramo ($)",
            "envio_gratis_desde": "Envío gratis desde ($)",
        }
        widgets = {
            "logo": forms.FileInput(
                attrs={"accept": "image/jpeg,image/png,image/webp", "class": "perfil-input-archivo"}
            ),
            "sitio_web": forms.URLInput(attrs={"placeholder": "https://tu-tienda.com o Instagram"}),
            "descripcion": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Describe qué vende tu negocio, horarios de atención o tiempos de despacho...",
                }
            ),
        }
        help_texts = {
            "logo": "Formatos JPG, PNG o WebP · Tamaño máximo 5 MB.",
            "tarifa_envio_base": "Deja 0 si coordinas el envío directamente o no cobras tarifa base.",
            "tarifa_envio_por_kg": "Valor adicional por cada kg (o fracción) según el peso de los productos.",
            "envio_gratis_desde": "Si los productos del pedido alcanzan este monto, el envío cuesta $0.",
        }

    def __init__(self, *args, **kwargs):
        """Aplica requisitos legales de contacto y deja opcionales los campos de tarifas de envío."""
        from .forms_tienda import hacer_obligatorios_datos_legales  # evita una importación circular

        super().__init__(*args, **kwargs)
        hacer_obligatorios_datos_legales(self)
        for campo in ("tarifa_envio_base", "tarifa_envio_por_kg", "envio_gratis_desde"):
            self.fields[campo].required = False

    def clean_direccion(self):
        """Valida la dirección pública de notificaciones del negocio."""
        return validar_direccion(self.cleaned_data.get("direccion"))

    def clean_sitio_web(self):
        """Exige esquema seguro http:// o https:// en el sitio web del negocio."""
        return validar_url_segura(self.cleaned_data.get("sitio_web"))

    def clean_logo(self):
        """Valida peso y firma del logo subido y lo reescala de forma segura."""
        from .archivos_seguros import sanitizar_imagen, validar_firma_archivo

        archivo = self.cleaned_data.get("logo")
        if isinstance(archivo, UploadedFile):
            if archivo.size > IMAGEN_TAMANO_MAXIMO:
                raise forms.ValidationError("El logo no puede superar los 5 MB.")
            validar_firma_archivo(archivo, permitir_pdf=False, max_bytes=IMAGEN_TAMANO_MAXIMO)
            return sanitizar_imagen(archivo, max_lado=1024)
        return archivo

    def save(self, commit=True):
        """Guarda los datos de la empresa y borra el logo si se marcó quitarlo sin subir uno nuevo."""
        empresa = super().save(commit=False)
        if self.cleaned_data.get("quitar_logo") and not isinstance(self.cleaned_data.get("logo"), UploadedFile):
            empresa.logo = None
        if commit:
            empresa.save()
        return empresa

    def clean_tarifa_envio_base(self):
        """Devuelve 0 cuando la tarifa base de envío se deja vacía."""
        from decimal import Decimal
        return self.cleaned_data.get("tarifa_envio_base") or Decimal("0")

    def clean_tarifa_envio_por_kg(self):
        """Devuelve 0 cuando el recargo por kilogramo se deja vacío."""
        from decimal import Decimal
        return self.cleaned_data.get("tarifa_envio_por_kg") or Decimal("0")

    def clean_envio_gratis_desde(self):
        """Devuelve 0 cuando el umbral de envío gratis se deja vacío."""
        from decimal import Decimal
        return self.cleaned_data.get("envio_gratis_desde") or Decimal("0")


class MovimientoForm(forms.Form):
    """Entrada o ajuste de stock. Las SALIDAS solo ocurren al facturar."""

    def __init__(self, *args, empresa=None, **kwargs):
        """Agrega selector de bodega cuando la empresa tiene más de una bodega activa."""
        super().__init__(*args, **kwargs)
        activas = Bodega.objects.filter(empresa=empresa, activa=True) if empresa else Bodega.objects.none()
        if activas.count() > 1:
            self.fields["bodega"] = forms.ModelChoiceField(
                label="Bodega", queryset=activas, initial=activas.filter(es_principal=True).first(),
                empty_label=None,
            )

    tipo = forms.ChoiceField(
        label="Tipo de movimiento",
        choices=[
            (MovimientoInventario.Tipo.ENTRADA, "Entrada (compra a proveedor, devolución)"),
            (MovimientoInventario.Tipo.AJUSTE, "Ajuste (conteo físico, daño, pérdida)"),
        ],
    )
    cantidad = forms.IntegerField(
        label="Cantidad",
        min_value=-limites.CANTIDAD_MAXIMA,
        max_value=limites.CANTIDAD_MAXIMA,
        help_text=f"En un ajuste usa un número negativo para restar. Ejemplo: -2. Máximo "
                  f"{limites.formato(limites.CANTIDAD_MAXIMA)} unidades por movimiento.",
    )
    referencia = forms.CharField(
        label="Referencia", max_length=60, required=False,
        help_text="Ejemplo: Factura proveedor 4521, Conteo de fin de mes.",
    )

    def clean(self):
        """Valida que las entradas sean positivas y los ajustes distintos de cero."""
        datos = super().clean()
        tipo = datos.get("tipo")
        cantidad = datos.get("cantidad")
        if cantidad is not None:
            if tipo == MovimientoInventario.Tipo.ENTRADA and cantidad <= 0:
                self.add_error("cantidad", "Una entrada debe ser mayor que cero.")
            if tipo == MovimientoInventario.Tipo.AJUSTE and cantidad == 0:
                self.add_error("cantidad", "Un ajuste no puede ser cero.")
        return datos


class PerfilUsuarioForm(forms.ModelForm):
    """Formulario de usuario. Campos: foto, first_name, last_name, cargo, telefono, descripcion, quitar_foto."""
    quitar_foto = forms.BooleanField(required=False, label="Quitar foto actual")

    class Meta:
        model = Usuario
        fields = ["foto", "first_name", "last_name", "cargo", "telefono", "descripcion"]
        labels = {
            "foto": "Foto de perfil",
            "first_name": "Nombres",
            "last_name": "Apellidos",
            "cargo": "Cargo o especialidad",
            "telefono": "Teléfono de contacto",
            "descripcion": "Sobre mí / descripción",
        }
        widgets = {
            "foto": forms.FileInput(
                attrs={"accept": "image/jpeg,image/png,image/webp", "class": "perfil-input-archivo"}
            ),
            "descripcion": forms.Textarea(
                attrs={"rows": 4, "placeholder": "Cuéntanos brevemente sobre ti, tu rol o tu experiencia..."}
            ),
            "cargo": forms.TextInput(attrs={"placeholder": "Ej. Administrador, Asesor comercial, Contador..."}),
            "telefono": forms.TextInput(attrs={"placeholder": "Ej. 300 123 4567", "inputmode": "tel"}),
        }
        help_texts = {
            "foto": "Formatos JPG, PNG o WebP · Tamaño máximo 5 MB.",
        }

    def __init__(self, *args, **kwargs):
        """Agrega validación de formato al teléfono de contacto opcional."""
        from django.core.validators import RegexValidator

        super().__init__(*args, **kwargs)
        self.fields["telefono"].validators.append(
            RegexValidator(
                r"^\+?[0-9\s-]{7,20}$",
                "Escribe un teléfono válido (7 a 20 caracteres: números, espacios, guion o + al inicio).",
            )
        )

    def clean_first_name(self):
        """Valida que el nombre del usuario no esté vacío y solo use caracteres reales."""
        valor = validar_nombre_persona(self.cleaned_data.get("first_name"))
        if not valor:
            raise forms.ValidationError("Ingresa tu nombre.")
        return valor

    def clean_last_name(self):
        """Valida que los apellidos sean obligatorios y usen caracteres reales de persona."""
        valor = validar_nombre_persona(self.cleaned_data.get("last_name"))
        if not valor:
            raise forms.ValidationError("Ingresa tus apellidos.")
        return valor

    def clean_telefono(self):
        from .validadores import validar_telefono

        valor = (self.cleaned_data.get("telefono") or "").strip()
        if valor:
            validar_telefono(valor)
        return valor
    def clean_cargo(self):
        """Valida que el cargo o especialidad no contenga código ni símbolos inválidos."""
        return validar_nombre_negocio(self.cleaned_data.get("cargo"))

    def clean_foto(self):
        """Valida tamaño y firma de la foto de perfil y la sanitiza antes de guardarla."""
        from .archivos_seguros import sanitizar_imagen, validar_firma_archivo

        archivo = self.cleaned_data.get("foto")
        if isinstance(archivo, UploadedFile):
            if archivo.size > IMAGEN_TAMANO_MAXIMO:
                raise forms.ValidationError("La foto no puede superar los 5 MB.")
            validar_firma_archivo(archivo, permitir_pdf=False, max_bytes=IMAGEN_TAMANO_MAXIMO)
            return sanitizar_imagen(archivo, max_lado=1024)
        return archivo

    def save(self, commit=True):
        """Guarda el perfil y elimina la foto actual si el usuario marcó quitarla."""
        usuario = super().save(commit=False)
        if self.cleaned_data.get("quitar_foto") and not isinstance(self.cleaned_data.get("foto"), UploadedFile):
            usuario.foto = None
        if commit:
            usuario.save()
        return usuario

class BodegaForm(forms.Form):
    """Formulario. Campos: nombre, direccion, es_principal, vende_en_linea."""
    nombre = forms.CharField(label="Nombre", max_length=80, help_text="Ejemplo: Bodega norte, Local centro.")
    direccion = forms.CharField(label="Dirección", max_length=200, required=False)
    es_principal = forms.BooleanField(
        label="Bodega principal", required=False,
        help_text="Recibe las compras y la producción, y es la bodega por defecto en el panel.",
    )
    vende_en_linea = forms.BooleanField(
        label="Vende en línea", required=False,
        help_text="El marketplace reserva el stock de esta bodega.",
    )

    def clean_nombre(self):
        """Valida el nombre de la bodega."""
        return validar_nombre_negocio(self.cleaned_data["nombre"])

    def clean_direccion(self):
        """Valida la dirección de la bodega si se proporciona."""
        return validar_direccion(self.cleaned_data.get("direccion"))


class TrasladoForm(forms.Form):
    """Formulario. Campos: origen, destino, cantidad."""
    origen = forms.ModelChoiceField(label="Desde", queryset=Bodega.objects.none(), empty_label=None)
    destino = forms.ModelChoiceField(label="Hacia", queryset=Bodega.objects.none(), empty_label=None)
    cantidad = forms.IntegerField(label="Cantidad", min_value=1, max_value=limites.CANTIDAD_MAXIMA)

    def __init__(self, *args, empresa, **kwargs):
        """Carga las bodegas activas de la empresa como opciones de origen y destino."""
        super().__init__(*args, **kwargs)
        activas = Bodega.objects.filter(empresa=empresa, activa=True)
        self.fields["origen"].queryset = activas
        self.fields["destino"].queryset = activas

    def clean(self):
        """Impide registrar traslados donde la bodega de origen y destino sean la misma."""
        datos = super().clean()
        if datos.get("origen") and datos.get("origen") == datos.get("destino"):
            self.add_error("destino", "Elige una bodega distinta a la de origen.")
        return datos
