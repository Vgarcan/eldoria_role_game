"""Formularios del contenido del mundo que comparten el taller y el admin."""
from django import forms
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext_lazy as _

from engine.economy import coins, gold, silver
from main.images import ACCEPT, ImageUploadError

from .images import process_world_image
from .models import Asset

# Lo más que cabe en un campo de dinero de la base de datos (PositiveIntegerField), en cobre.
MAX_COPPER = 2_147_483_647
COIN_UNITS = (('mo', _('mo')), ('mp', _('mp')), ('mc', _('mc')))


class MoneyWidget(forms.MultiWidget):
    """Tres casillas, monedas de oro, de plata y de cobre, para escribir «15 mo» y no «1500 mc»."""

    template_name = 'world/widgets/money.html'
    use_fieldset = True

    def __init__(self, attrs=None):
        box = {'min': '0', 'inputmode': 'numeric', 'class': 'money-input__box'}
        super().__init__({unit: forms.NumberInput(attrs=box) for unit, _label in COIN_UNITS}, attrs)

    def decompress(self, value):
        if value in (None, ''):
            return [None, None, None]
        return list(coins(int(value)))

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        for subwidget, (_unit, label) in zip(context['widget']['subwidgets'], COIN_UNITS, strict=True):
            subwidget['unit'] = label
        return context


class MoneyField(forms.MultiValueField):
    """Una cantidad de dinero, que se guarda en cobre (1 mo = 10 mp = 100 mc). Sin `required`, las
    tres casillas vacías dan None (en una tienda: «el valor del objeto»)."""

    widget = MoneyWidget
    default_error_messages = {'too_much': _('Es demasiado dinero.')}

    def __init__(self, **kwargs):
        parts = tuple(forms.IntegerField(min_value=0, max_value=MAX_COPPER, required=False) for _unit in COIN_UNITS)
        super().__init__(fields=parts, require_all_fields=False, **kwargs)

    def compress(self, values):
        if not values or all(value in (None, '') for value in values):
            return None
        gold_coins, silver_coins, copper_coins = (value or 0 for value in values)
        total = gold(gold_coins) + silver(silver_coins) + copper_coins
        if total > MAX_COPPER:
            raise ValidationError(self.error_messages['too_much'], code='too_much')
        return total

ASSET_KINDS = (
    (Asset.Kind.MAP, _('Mapa')), (Asset.Kind.ILLUSTRATION, _('Ilustración')),
    (Asset.Kind.PORTRAIT, _('Retrato')), (Asset.Kind.ITEM, _('Objeto')),
)


class AssetForm(forms.ModelForm):
    """Una imagen del mundo. El archivo subido se valida y se recodifica (`world/images.py`)."""

    kind = forms.ChoiceField(label=_('Tipo'), choices=ASSET_KINDS)

    class Meta:
        model = Asset
        fields = ['title', 'kind', 'file', 'credit']
        labels = {'title': _('Título'), 'file': _('Imagen'), 'credit': _('Autoría y licencia')}
        help_texts = {
            'title': _('Para encontrarla después: «Mapa de Villa del Roble».'),
            'credit': _('Quién la hizo y con qué licencia, si no es tuya.'),
        }
        widgets = {'file': forms.ClearableFileInput(attrs={'accept': ACCEPT})}

    def clean_file(self):
        upload = self.cleaned_data.get('file')
        if isinstance(upload, UploadedFile):  # una imagen nueva; si no, la que ya tenía
            try:
                return process_world_image(upload)
            except ImageUploadError as error:
                raise error.as_validation_error() from error
        return upload


class AssetEditForm(AssetForm):
    """Título, tipo y autoría de una imagen ya subida (el archivo no se cambia)."""

    class Meta(AssetForm.Meta):
        fields = ['title', 'kind', 'credit']
