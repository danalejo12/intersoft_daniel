"""Formularios del ERP con relaciones limitadas a la empresa activa."""
import uuid

from django import forms
from django.db.models import Exists, F, OuterRef

from . import models


class FormularioERP(forms.ModelForm):
    """Formulario base del ERP que restringe relaciones al ámbito de la empresa activa."""
    def __init__(self, *args, empresa, **kwargs):
        """Asigna la empresa a la instancia, filtra relaciones activas y ajusta widgets de fecha y texto."""
        super().__init__(*args, **kwargs)
        self.instance.empresa = empresa
        # Restringe los selectores foráneos a registros activos de la empresa actual
        for campo in self.fields.values():
            if isinstance(campo, forms.ModelChoiceField):
                campo.empty_label = "Selecciona una opción"
                campo.queryset = campo.queryset.filter(empresa=empresa)
                if hasattr(campo.queryset.model, "activo"):
                    campo.queryset = campo.queryset.filter(activo=True)
                elif hasattr(campo.queryset.model, "activa"):
                    campo.queryset = campo.queryset.filter(activa=True)
            if isinstance(campo, forms.DateTimeField):
                campo.widget = forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"})
            elif isinstance(campo, forms.DateField):
                campo.widget = forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
            elif isinstance(campo.widget, forms.Textarea):
                campo.widget.attrs["rows"] = 3


def formulario(modelo, campos):
    """Construye un ModelForm ERP limitado al modelo y lista de campos especificados."""
    return forms.modelform_factory(modelo, form=FormularioERP, fields=campos)


class MovimientoForm(forms.Form):
    """Formulario. Campos: cuenta, tipo, fecha, concepto, monto, cartera, referencia, operacion."""
    cuenta = forms.ModelChoiceField(queryset=models.CuentaTesoreria.objects.none(), empty_label="Selecciona una cuenta")
    tipo = forms.ChoiceField(choices=[("ingreso", "Ingreso"), ("egreso", "Egreso")])
    fecha = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    concepto = forms.CharField(max_length=200)
    monto = forms.DecimalField(max_digits=14, decimal_places=2, min_value=0.01)
    cartera = forms.ModelChoiceField(
        queryset=models.CuentaCartera.objects.none(),
        required=False,
        empty_label="Sin aplicar a cartera",
        label="Aplicar a cuenta por cobrar / pagar",
    )
    referencia = forms.CharField(max_length=100, required=False)
    operacion = forms.UUIDField(widget=forms.HiddenInput, initial=uuid.uuid4)

    def __init__(self, *args, empresa, **kwargs):
        """Carga las cuentas de tesorería activas y las cuentas de cartera con saldo pendiente de la empresa."""
        super().__init__(*args, **kwargs)
        self.fields["cuenta"].queryset = models.CuentaTesoreria.objects.filter(empresa=empresa, activa=True)
        self.fields["cartera"].queryset = models.CuentaCartera.objects.filter(empresa=empresa, abonado__lt=F("total"))


class CarteraFacturaForm(forms.Form):
    """Formulario. Campos: factura, vencimiento."""
    factura = forms.ModelChoiceField(queryset=models.Factura.objects.none(), empty_label="Selecciona una factura")
    vencimiento = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, empresa, **kwargs):
        """Filtra facturas emitidas sin cartera ni pagos en línea, pendientes o POS asociados."""
        super().__init__(*args, **kwargs)
        # Subconsultas para descartar facturas que ya tienen cobro aprobado, pendiente o en caja
        pagos_aprobados = models.Pago.objects.filter(
            factura=OuterRef("pk"), estado=models.Pago.Estado.APROBADO
        )
        pagos_pendientes = models.Pago.objects.filter(
            factura=OuterRef("pk"), estado=models.Pago.Estado.PENDIENTE
        )
        pedidos_pagados = models.Pedido.objects.filter(
            factura=OuterRef("pk"), estado=models.Pedido.Estado.PAGADO
        )
        pagos_pos = models.PagoCaja.objects.filter(factura=OuterRef("pk"))
        self.fields["factura"].queryset = (
            models.Factura.objects.filter(
                empresa=empresa,
                estado=models.Factura.Estado.EMITIDA,
                total__gt=0,
                cuentacartera__isnull=True,
            )
            .exclude(Exists(pagos_aprobados))
            .exclude(Exists(pagos_pendientes))
            .exclude(Exists(pedidos_pagados))
            .exclude(Exists(pagos_pos))
        )
