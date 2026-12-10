"""Formularios del taller. Las reglas del contenido (ciclos, zonas dentro del mapa…) son las del
modelo (`world/models.py`): las mismas que en el admin."""
from itertools import chain

from django import forms
from django.apps import apps
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db.models import Q
from django.forms.models import ModelChoiceIterator
from django.utils.text import slugify
from django.utils.translation import gettext, pgettext
from django.utils.translation import gettext_lazy as _

from engine.catalog import ARMORS, SHIELDS, WEAPONS
from engine.character import UNARMED
from game.templatetags.game_ui import ITEM_KINDS, PLACE_KINDS
from world.forms import MoneyField
from world.models import PACK_SLUGS, Asset, Item, Place, Route, Scenario, Shop, ShopItem

AREA_FIELDS = ('area_x', 'area_y', 'area_w', 'area_h')
MINUTES_WIDGET = forms.NumberInput(attrs={'min': '0', 'inputmode': 'numeric'})


class ModelErrorsAtTop:
    """Los errores que el modelo pone en un campo que este formulario no tiene van arriba.

    `Route.clean()` puede señalar el destino de un camino; en el formulario que solo cambia los
    minutos, Django no sabría dónde ponerlo y fallaría (ValueError).
    """

    def add_error(self, field, error):
        if field is None and isinstance(error, ValidationError) and hasattr(error, 'error_dict'):
            regrouped: dict[str, list] = {}
            for name, errors in error.error_dict.items():
                regrouped.setdefault(name if name in self.fields else NON_FIELD_ERRORS, []).extend(errors)
            error = ValidationError(regrouped)
        super().add_error(field, error)


class PlaceChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, place):
        return f'{place.display_name} ({PLACE_KINDS.get(place.kind, "")})'


class PlacesByParent(ModelChoiceIterator):
    """Los lugares agrupados por el lugar de fuera, por orden alfabético; los que no están dentro
    de ninguno, al final."""

    def __iter__(self):
        if self.field.empty_label is not None:
            yield ('', self.field.empty_label)
        groups: dict[int | None, tuple[str, list]] = {}
        for place in self.queryset:
            parent = place.parent
            label = parent.display_name if parent else str(_('Fuera de todo'))
            groups.setdefault(place.parent_id, (label, []))[1].append(self.choice(place))
        for _parent, (label, choices) in sorted(groups.items(), key=lambda pair: (pair[0] is None, pair[1][0])):
            yield (label, choices)


class GroupedPlaceChoiceField(PlaceChoiceField):
    iterator = PlacesByParent


class AssetChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, asset):
        return asset.title


def descendants(place: Place) -> set[int]:
    """Ids de todo lo que hay dentro de un lugar, a cualquier profundidad."""
    found, frontier = set(), [place.pk]
    while frontier:
        frontier = [pk for pk in Place.objects.filter(parent_id__in=frontier).values_list('pk', flat=True)
                    if pk not in found]
        found.update(frontier)
    return found


# Palabras que usan las direcciones del taller para crear (`lugares/nuevo/`, `tiendas/nueva/`): un
# lugar, un objeto o una tienda con esa clave no se podría abrir.
RESERVED_SLUGS = frozenset({'nuevo', 'nueva'})


def slug_taken(model, slug: str) -> bool:
    return slug in RESERVED_SLUGS or model.objects.filter(slug__iexact=slug).exists()


def free_slug(name: str, model=Place, fallback: str = 'lugar') -> str:
    """Clave a partir del nombre, como las del mundo de ejemplo («posada_del_roble»), sin repetir."""
    base = (slugify(name).replace('-', '_') or fallback)[:36]
    slug, n = base, 2
    while slug_taken(model, slug):
        slug, n = f'{base}_{n}', n + 1
    return slug


class SlugOnCreate:
    """La clave se elige al crear (o sale del nombre) y después queda fija: las partidas y su
    historial se refieren a ella."""

    slug_fallback = 'clave'
    slug_taken = _('Ya hay otro con esa clave.')

    def add_slug_field(self):
        if not self.instance.pk:
            model = self._meta.model
            self.fields['slug'] = forms.SlugField(
                label=_('Clave'), max_length=model._meta.get_field('slug').max_length, required=False,
                help_text=_('Identificador fijo, en minúsculas y sin espacios. Si lo dejas vacío, sale del '
                            'nombre. No se puede cambiar después.'))

    def clean_slug(self):
        # En minúsculas, como dice la ayuda: «Posada» y «posada» serían dos claves casi iguales.
        slug = (self.cleaned_data.get('slug') or '').lower()
        if slug in RESERVED_SLUGS:
            raise forms.ValidationError(_('«%(slug)s» no se puede usar como clave: elige otra.') % {'slug': slug})
        if slug and slug_taken(self._meta.model, slug):
            raise forms.ValidationError(self.slug_taken)
        return slug

    def save(self, commit=True):
        obj = super().save(commit=False)
        if not obj.pk:
            obj.slug = self.cleaned_data.get('slug') or free_slug(obj.name, self._meta.model, self.slug_fallback)
        if commit:
            obj.save()
            self._save_m2m()
        return obj


class PlaceForm(SlugOnCreate, forms.ModelForm):
    """Ficha de un lugar. La zona se marca en el mapa del lugar de fuera (`zone_parent` dice en
    cuál se dibujó): si se cambia el lugar de fuera, la zona de antes ya no vale y se quita."""

    slug_fallback = 'lugar'
    slug_taken = _('Ya hay un lugar con esa clave.')

    kind = forms.ChoiceField(label=_('Tipo'), choices=list(PLACE_KINDS.items()))
    parent = PlaceChoiceField(label=_('Dentro de'), queryset=Place.objects.none(), required=False,
                              empty_label=_('— Ninguno: está fuera de todo —'))
    image = AssetChoiceField(label=_('Ilustración'), queryset=Asset.objects.none(), required=False,
                             empty_label=_('— La del lugar de fuera —'))
    map = AssetChoiceField(label=_('Mapa propio'), queryset=Asset.objects.none(), required=False,
                           empty_label=_('— Sin mapa —'))
    zone_parent = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = Place
        fields = ['name', 'name_en', 'kind', 'parent', 'description', 'description_en', 'image', 'map',
                  'entry_minutes', 'order', *AREA_FIELDS]
        labels = {
            'name': _('Nombre'), 'name_en': _('Nombre en inglés'),
            'description': _('Descripción'), 'description_en': _('Descripción en inglés'),
            'entry_minutes': _('Minutos para entrar o salir'), 'order': _('Orden'),
            'area_x': 'x', 'area_y': 'y', 'area_w': _('ancho'), 'area_h': _('alto'),
        }
        help_texts = {
            'description': _('Lo que se ve al llegar. Es lo que el narrador cuenta del sitio.'),
            'entry_minutes': _('Lo que se tarda en ir de aquí al lugar de fuera, o al revés.'),
            'order': _('Para ordenar los lugares de dentro de uno mismo: primero los números bajos.'),
        }
        widgets = {
            'description': forms.Textarea(attrs={'rows': 4}),
            'description_en': forms.Textarea(attrs={'rows': 4}),
            **{name: forms.NumberInput(attrs={'step': '0.0001', 'min': '0', 'max': '1'}) for name in AREA_FIELDS},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        parents = Place.objects.order_by('name')
        if self.instance.pk:
            parents = parents.exclude(pk__in={self.instance.pk, *descendants(self.instance)})
        self.fields['parent'].queryset = parents
        self.fields['image'].queryset = Asset.objects.order_by('title')
        self.fields['map'].queryset = Asset.objects.filter(kind=Asset.Kind.MAP).order_by('title')
        self.add_slug_field()
        self.zone_dropped = False

    def zones_on_old_map(self) -> list[Place]:
        """Si se cambia o se quita el mapa propio, los lugares de dentro que tenían la zona marcada en
        el de antes (son fracciones de aquel mapa: hay que revisarlas)."""
        if not self.instance.pk or 'map' not in self.changed_data:
            return []
        return list(self.instance.children.filter(area_w__isnull=False).order_by('order', 'name'))

    def zone_owner(self) -> Place | None:
        """El lugar de fuera en cuyo mapa se dibuja la zona, si lo tiene: el elegido en el
        formulario (si se ha enviado y es válido) o, si no, el que ya tenía."""
        cleaned = getattr(self, 'cleaned_data', {})
        if 'parent' in cleaned:
            parent = cleaned['parent']
        elif not self.is_bound and 'parent' in self.initial:
            parent = Place.objects.filter(pk=getattr(self.initial['parent'], 'pk', self.initial['parent'])).first()
        else:
            parent = self.instance.parent if self.instance.parent_id else None
        return parent if parent is not None and parent.map_id is not None else None

    def clean(self):
        cleaned = super().clean()
        parent = cleaned.get('parent')
        area = [cleaned.get(name) for name in AREA_FIELDS]
        drawn_on = cleaned.get('zone_parent') or ''
        on_this_map = parent is not None and parent.map_id is not None and parent.slug == drawn_on
        if not on_this_map and (any(v is not None for v in area) or self.instance.has_area):
            # La zona era del mapa de otro lugar (o el de fuera ya no tiene mapa): no vale aquí.
            for name in AREA_FIELDS:
                cleaned[name] = None
            self.zone_dropped = True
            # Si hay que volver a pintar el formulario, sin la zona de antes.
            self.data = self.data.copy()
            for name in AREA_FIELDS:
                self.data[self.add_prefix(name)] = ''
        return cleaned


def route_targets(origin: Place):
    """Adónde puede llevar un camino nuevo desde `origin`: a un lugar concreto que no sea él mismo,
    ni su lugar de fuera ni uno de dentro (para eso están sus minutos para entrar o salir), y
    con el que aún no tenga camino."""
    linked = Route.objects.filter(Q(origin=origin) | Q(destination=origin)).values_list('origin_id', 'destination_id')
    taken = {origin.pk, origin.parent_id, *origin.children.values_list('pk', flat=True), *chain.from_iterable(linked)}
    return (Place.objects.exclude(kind__in=Place.CONTAINERS).exclude(pk__in=taken - {None})
            .select_related('parent').order_by('order', 'name'))


class RouteForm(ModelErrorsAtTop, forms.ModelForm):
    """Camino nuevo desde un lugar. Se recorre en los dos sentidos."""

    destination = GroupedPlaceChoiceField(label=_('Hasta'), queryset=Place.objects.none(),
                                          empty_label=_('— Elige adónde lleva —'))

    class Meta:
        model = Route
        fields = ['destination', 'minutes']
        labels = {'minutes': _('Minutos de viaje')}
        help_texts = {'minutes': _('Lo que se tarda en llegar, en un sentido o en el otro.')}
        widgets = {'minutes': MINUTES_WIDGET}

    def __init__(self, *args, origin: Place, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.origin = origin
        self.fields['destination'].queryset = route_targets(origin)


class RouteMinutesForm(ModelErrorsAtTop, forms.ModelForm):
    """Cambiar lo que se tarda por un camino que ya existe."""

    class Meta:
        model = Route
        fields = ['minutes']
        labels = {'minutes': _('Minutos de viaje')}
        widgets = {'minutes': MINUTES_WIDGET}


# ------------------------------------------------------------------------------- Objetos
def mechanics_text(kind: str, base: str) -> str:
    """La mecánica del manual de un arma, armadura o escudo, en el idioma de la página: «1d8 · a dos
    manos», «CA +5». Vacío si no tiene."""
    if kind == 'weapon' and base in WEAPONS:
        weapon = WEAPONS[base]
        extras = [gettext('a dos manos')] if weapon.two_handed else []
        extras += [gettext('a distancia')] if weapon.ranged else []
        return ' · '.join([str(weapon.damage), *extras])
    table = {'armor': ARMORS, 'shield': SHIELDS}.get(kind, {})
    if base in table:
        return gettext('CA +%(n)s') % {'n': table[base].ac_bonus}
    return ''


def base_choices() -> list:
    """Las entradas del manual de las que un arma, una armadura o un escudo sacan su mecánica."""
    def entries(kind, table, name):
        return [(key, f'{name(entry.name)} · {mechanics_text(kind, key)}') for key, entry in table.items()
                if key != UNARMED]

    return [('', gettext('— Ninguna: no es arma, armadura ni escudo —')),
            (gettext('Armas'), entries('weapon', WEAPONS, gettext)),
            (gettext('Armaduras'), entries('armor', ARMORS, gettext)),
            (gettext('Escudos'), entries('shield', SHIELDS, lambda name: pgettext('escudo', name)))]


class MechanicsSelect(forms.Select):
    """Cada entrada del manual lleva su tipo (`data-kind`): el JS deja ver solo las del tipo elegido
    (static/js/components/item-form.js). Sin JS se ven todas y el modelo rechaza la que no encaja."""

    KINDS = {**dict.fromkeys(WEAPONS, 'weapon'), **dict.fromkeys(ARMORS, 'armor'), **dict.fromkeys(SHIELDS, 'shield')}

    def create_option(self, name, value, *args, **kwargs):
        option = super().create_option(name, value, *args, **kwargs)
        if value in self.KINDS:
            option['attrs']['data-kind'] = self.KINDS[value]
        return option


class ItemForm(ModelErrorsAtTop, SlugOnCreate, forms.ModelForm):
    """Un objeto del catálogo. Lo que no se puede cambiar (E1: está en los packs de inicio o alguien
    lo lleva puesto) sale bloqueado y con el porqué; el modelo lo comprueba de todas formas."""

    slug_fallback = 'objeto'
    slug_taken = _('Ya hay un objeto con esa clave.')

    kind = forms.ChoiceField(label=_('Tipo'), choices=list(ITEM_KINDS.items()))
    base = forms.ChoiceField(label=_('Mecánica del manual'), required=False,
                             widget=MechanicsSelect(attrs={'data-mechanics': ''}),
                             help_text=_('Solo armas, armaduras y escudos: de qué entrada del manual saca '
                                         'el daño o la CA.'))
    value = MoneyField(label=_('Valor'), help_text=_('Es el precio si la tienda no pone otro. Al '
                                                     'comprárselo al jugador, el comerciante paga la mitad.'))
    image = AssetChoiceField(label=_('Imagen'), queryset=Asset.objects.none(), required=False,
                             empty_label=_('— Un icono según el tipo —'))

    class Meta:
        model = Item
        fields = ['name', 'name_en', 'kind', 'base', 'value', 'image', 'description', 'description_en']
        labels = {'name': _('Nombre'), 'name_en': _('Nombre en inglés'), 'description': _('Descripción'),
                  'description_en': _('Descripción en inglés')}
        widgets = {'description': forms.Textarea(attrs={'rows': 3}),
                   'description_en': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['base'].choices = base_choices()
        # Imágenes de objeto, y la que tenga ya aunque sea de otro tipo.
        self.fields['image'].queryset = (Asset.objects.filter(Q(kind=Asset.Kind.ITEM) | Q(pk=self.instance.image_id))
                                         .order_by('title'))
        self.add_slug_field()
        self.locked = self.locked_reason()
        if self.locked:
            for name in ('kind', 'base'):
                self.fields[name].disabled = True

    def locked_reason(self) -> str:
        """Por qué no se pueden cambiar su tipo y su mecánica, o '' si se puede."""
        if not self.instance.pk:
            return ''
        if self.instance.slug in PACK_SLUGS:
            return gettext('Está en los packs de inicio del manual: los héroes nuevos lo reciben con este tipo y '
                           'esta mecánica.')
        worn = apps.get_model('game', 'InventoryItem').objects.filter(item=self.instance, equipped=True).count()
        if worn:
            return gettext('Lo llevan puesto %(n)s héroe(s): cambiarlo les cambiaría el equipo a mitad de '
                           'partida.') % {'n': worn}
        return ''


# ------------------------------------------------------------------------------- Tiendas
class ItemsByKind(ModelChoiceIterator):
    """Los objetos agrupados por tipo, en el orden del catálogo."""

    def __iter__(self):
        if self.field.empty_label is not None:
            yield ('', self.field.empty_label)
        groups: dict[str, list] = {}
        for item in self.queryset:
            groups.setdefault(item.kind, []).append(self.choice(item))
        for kind, label in ITEM_KINDS.items():
            if kind in groups:
                yield (str(label), groups[kind])


class ItemChoiceField(forms.ModelChoiceField):
    iterator = ItemsByKind

    def label_from_instance(self, item):
        return item.display_name


def concrete_places():
    """Donde se puede estar (y por eso donde puede haber una tienda o empezar un escenario): un lugar
    concreto, no una región o un reino."""
    return Place.objects.exclude(kind__in=Place.CONTAINERS).select_related('parent').order_by('order', 'name')


class ShopForm(SlugOnCreate, forms.ModelForm):
    """Un comerciante: dónde está, si compra y sus textos. Lo que vende se añade en su ficha."""

    slug_fallback = 'tienda'
    slug_taken = _('Ya hay una tienda con esa clave.')

    place = GroupedPlaceChoiceField(label=_('Dónde está'), queryset=Place.objects.none(),
                                    empty_label=_('— Elige el lugar —'))

    class Meta:
        model = Shop
        fields = ['name', 'name_en', 'place', 'buys', 'description', 'description_en']
        labels = {'name': _('Nombre'), 'name_en': _('Nombre en inglés'), 'buys': _('Compra objetos al jugador'),
                  'description': _('Descripción'), 'description_en': _('Descripción en inglés')}
        help_texts = {'description': _('Lo que se ve al entrar: el comerciante y su tienda.'),
                      'buys': _('Si no, en ella solo se compra.')}
        widgets = {'description': forms.Textarea(attrs={'rows': 3}),
                   'description_en': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['place'].queryset = concrete_places()
        self.add_slug_field()


ARTICLE_LABELS = {'price': _('Precio'), 'stock': _('Existencias')}
ARTICLE_HELP = {'price': _('Vacío: el valor del objeto.'),
                'stock': _('Unidades que tiene en cada partida al empezar. Vacío: sin límite.')}


class ShopItemForm(ModelErrorsAtTop, forms.ModelForm):
    """Un artículo nuevo de una tienda: un objeto del catálogo que aún no vende."""

    item = ItemChoiceField(label=_('Objeto'), queryset=Item.objects.none(), empty_label=_('— Elige un objeto —'))
    price = MoneyField(label=ARTICLE_LABELS['price'], required=False, help_text=ARTICLE_HELP['price'])

    class Meta:
        model = ShopItem
        fields = ['item', 'price', 'stock']
        labels = ARTICLE_LABELS
        help_texts = ARTICLE_HELP
        widgets = {'stock': forms.NumberInput(attrs={'min': '0', 'inputmode': 'numeric'})}

    def __init__(self, *args, shop: Shop, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.shop = shop
        self.fields['item'].queryset = Item.objects.exclude(
            pk__in=ShopItem.objects.filter(shop=shop).values('item')).order_by('name')


class ShopItemEditForm(ModelErrorsAtTop, forms.ModelForm):
    """Cambiar el precio o las existencias de un artículo."""

    price = MoneyField(label=ARTICLE_LABELS['price'], required=False, help_text=ARTICLE_HELP['price'])

    class Meta:
        model = ShopItem
        fields = ['price', 'stock']
        labels = ARTICLE_LABELS
        help_texts = ARTICLE_HELP
        widgets = {'stock': forms.NumberInput(attrs={'min': '0', 'inputmode': 'numeric'})}


class ScenarioForm(SlugOnCreate, forms.ModelForm):
    """Un escenario: el punto de partida de una aventura. Las partidas lo buscan por su clave."""

    slug_fallback = 'escenario'
    slug_taken = _('Ya hay un escenario con esa clave.')

    start = GroupedPlaceChoiceField(
        label=_('Dónde empieza'), queryset=Place.objects.none(), empty_label=_('— Elige el lugar —'),
        help_text=_('Las partidas nuevas de este escenario empiezan aquí. Las que ya están en marcha no se mueven.'))

    class Meta:
        model = Scenario
        fields = ['name', 'name_en', 'start', 'description', 'description_en']
        labels = {'name': _('Nombre'), 'name_en': _('Nombre en inglés'),
                  'description': _('Descripción'), 'description_en': _('Descripción en inglés')}
        help_texts = {'description': _('De qué va, para ti y para otros autores. De momento no se ve en la partida.')}
        widgets = {'description': forms.Textarea(attrs={'rows': 4}),
                   'description_en': forms.Textarea(attrs={'rows': 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['start'].queryset = concrete_places()
        self.add_slug_field()
