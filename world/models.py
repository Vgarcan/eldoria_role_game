"""Contenido del mundo, reutilizable entre partidas: imágenes, lugares y sus caminos, objetos,
comerciantes y escenarios (docs/mundo.md).

Lo crea y lo ajusta el administrador; las partidas solo lo leen. Lo que es de cada partida
(dónde está el héroe, qué lleva, qué ha comprado) vive en la app `game`.
"""
from __future__ import annotations

from django.apps import apps
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils.translation import get_language

from engine.actions import MAX_ID_LEN
from engine.catalog import ARMORS, COMMON_PACK, SHIELDS, STARTER_PACKS, WEAPONS
from engine.character import UNARMED
from engine.economy import buy_price, sell_price
from engine.state import ITEM_KINDS, ItemSpec

# Claves de objeto que usan los packs de inicio del manual (engine/catalog.py).
PACK_SLUGS = frozenset(slug for pack in (COMMON_PACK, *STARTER_PACKS.values()) for slug, _ in pack)


def current_language() -> str:
    return (get_language() or 'es').split('-')[0]


class Translated(models.Model):
    """Nombre y descripción en español y, si se quiere, en inglés (si falta, se usa el español)."""

    name = models.CharField('nombre', max_length=80)
    name_en = models.CharField('nombre en inglés', max_length=80, blank=True)
    description = models.TextField('descripción', blank=True)
    description_en = models.TextField('descripción en inglés', blank=True)

    class Meta:
        abstract = True

    def __str__(self):
        return self.name

    def name_in(self, language: str) -> str:
        return self.name_en if language == 'en' and self.name_en else self.name

    def description_in(self, language: str) -> str:
        return self.description_en if language == 'en' and self.description_en else self.description

    @property
    def display_name(self) -> str:
        """Nombre en el idioma activo (el de la petición)."""
        return self.name_in(current_language())

    @property
    def display_description(self) -> str:
        return self.description_in(current_language())


class Asset(models.Model):
    """Imagen reutilizable: un mapa, la ilustración de un lugar, un retrato, un objeto…"""

    class Kind(models.TextChoices):
        MAP = 'map', 'Mapa'
        ILLUSTRATION = 'illustration', 'Ilustración'
        PORTRAIT = 'portrait', 'Retrato'
        ITEM = 'item', 'Objeto'

    title = models.CharField('título', max_length=100)
    kind = models.CharField('tipo', max_length=20, choices=Kind.choices, default=Kind.ILLUSTRATION)
    file = models.ImageField('imagen', upload_to='mundo/', width_field='width', height_field='height')
    width = models.PositiveIntegerField('ancho (px)', default=0, editable=False)
    height = models.PositiveIntegerField('alto (px)', default=0, editable=False)
    credit = models.CharField('autoría y licencia', max_length=200, blank=True)

    class Meta:
        verbose_name = 'imagen'
        verbose_name_plural = 'imágenes'
        ordering = ['title']

    def __str__(self):
        return self.title


def _fraction(label: str) -> models.FloatField:
    return models.FloatField(label, null=True, blank=True,
                             validators=[MinValueValidator(0.0), MaxValueValidator(1.0)])


class Place(Translated):
    """Un lugar: de la península entera a una habitación. Forman un árbol (`parent`).

    Un lugar con mapa propio es donde se registran los de dentro: cada uno marca su zona en ese
    mapa (`area_*`, en fracciones de su ancho y su alto) y en el juego se muestra ese recorte.
    Las regiones y los reinos solo agrupan: el héroe siempre está en un lugar concreto.
    """

    class Kind(models.TextChoices):
        REGION = 'region', 'Región'
        KINGDOM = 'kingdom', 'Reino'
        SETTLEMENT = 'settlement', 'Ciudad o pueblo'
        WILDERNESS = 'wilderness', 'Zona salvaje'
        STRUCTURE = 'structure', 'Estructura'
        ROOM = 'room', 'Interior'

    CONTAINERS = (Kind.REGION, Kind.KINGDOM)

    slug = models.SlugField('clave', max_length=MAX_ID_LEN, unique=True,
                            help_text='Identificador único y estable, en minúsculas: «posada_del_roble».')
    kind = models.CharField('tipo', max_length=20, choices=Kind.choices)
    parent = models.ForeignKey('self', verbose_name='dentro de', null=True, blank=True,
                               on_delete=models.PROTECT, related_name='children')
    map = models.ForeignKey(Asset, verbose_name='mapa propio', null=True, blank=True, on_delete=models.SET_NULL,
                            related_name='+', limit_choices_to={'kind': Asset.Kind.MAP},
                            help_text='Mapa en el que se registran los lugares de dentro.')
    image = models.ForeignKey(Asset, verbose_name='ilustración', null=True, blank=True,
                              on_delete=models.SET_NULL, related_name='+')
    area_x = _fraction('zona: x')
    area_y = _fraction('zona: y')
    area_w = _fraction('zona: ancho')
    area_h = _fraction('zona: alto')
    entry_minutes = models.PositiveSmallIntegerField(
        'minutos para entrar o salir', default=5,
        help_text='Lo que se tarda en ir de este lugar al de fuera, o al revés.')
    order = models.PositiveSmallIntegerField('orden', default=0)

    class Meta:
        verbose_name = 'lugar'
        verbose_name_plural = 'lugares'
        ordering = ['order', 'name']
        constraints = [
            models.CheckConstraint(
                condition=(Q(area_x__isnull=True, area_y__isnull=True, area_w__isnull=True, area_h__isnull=True)
                           | Q(area_x__isnull=False, area_y__isnull=False, area_w__gt=0, area_h__gt=0,
                               area_x__gte=0, area_y__gte=0,
                               area_x__lte=1.0001 - F('area_w'), area_y__lte=1.0001 - F('area_h'))),
                name='place_area_inside_map'),
            models.CheckConstraint(condition=~Q(parent=F('id')), name='place_not_own_parent'),
        ]

    @property
    def is_container(self) -> bool:
        return self.kind in self.CONTAINERS

    @property
    def has_area(self) -> bool:
        return self.area_w is not None

    @property
    def area(self) -> tuple[float, float, float, float] | None:
        return (self.area_x, self.area_y, self.area_w, self.area_h) if self.has_area else None

    def ancestors(self) -> list[Place]:
        """De dentro afuera: padre, abuelo… Se corta si hubiera un ciclo."""
        result, seen, node = [], {self.pk}, self.parent
        while node is not None and node.pk not in seen:
            result.append(node)
            seen.add(node.pk)
            node = node.parent
        return result

    @property
    def illustration(self) -> Asset | None:
        """Su ilustración o, si no tiene, la del primer lugar de fuera que la tenga: un almacén
        sin imagen propia se ve con la de su pueblo."""
        return next((node.image for node in (self, *self.ancestors()) if node.image_id is not None), None)

    def clean(self):
        errors = {}
        if self.parent is not None:
            inside_itself = self.parent.pk == self.pk or any(a.pk == self.pk for a in self.parent.ancestors())
            if self.pk is not None and inside_itself:
                errors['parent'] = 'Un lugar no puede estar dentro de sí mismo.'
            elif self.is_container and not self.parent.is_container:
                errors['parent'] = 'Una región o un reino solo puede estar dentro de otra región o reino.'
        values = (self.area_x, self.area_y, self.area_w, self.area_h)
        if any(v is not None for v in values):
            if any(v is None for v in values):
                errors['area_x'] = 'La zona necesita las cuatro medidas (x, y, ancho y alto) o ninguna.'
            elif self.parent is None or self.parent.map is None:
                errors['area_x'] = 'Para marcar la zona, el lugar de fuera tiene que tener mapa propio.'
            elif (self.area_w <= 0 or self.area_h <= 0
                  or self.area_x + self.area_w > 1.0001 or self.area_y + self.area_h > 1.0001):
                errors['area_x'] = 'La zona tiene que caber entera en el mapa (fracciones de 0 a 1).'
        if errors:
            raise ValidationError(errors)

    def exits(self) -> list[tuple[Place, int]]:
        """Lugares a los que se puede ir desde aquí y los minutos que se tarda.

        Sin caminos dibujados, se puede entrar en lo que hay dentro y salir a lo de fuera (lo que
        marca `entry_minutes`). Para ir más lejos hacen falta caminos (`Route`). Las regiones y los
        reinos no cuentan: no se puede estar «en un reino», solo en un lugar concreto de él.
        """
        found: dict[int, tuple[Place, int]] = {}

        def add(place: Place, minutes: int):
            if place.pk != self.pk and not place.is_container:
                known = found.get(place.pk)
                if known is None or minutes < known[1]:
                    found[place.pk] = (place, minutes)

        if self.parent is not None:
            add(self.parent, self.entry_minutes)
        for child in self.children.all():
            add(child, child.entry_minutes)
        for route in Route.objects.filter(Q(origin=self) | Q(destination=self)).select_related('origin', 'destination'):
            add(route.destination if route.origin_id == self.pk else route.origin, route.minutes)
        return list(found.values())


class Route(models.Model):
    """Camino entre dos lugares, en los dos sentidos."""

    origin = models.ForeignKey(Place, verbose_name='desde', on_delete=models.CASCADE, related_name='routes_out')
    destination = models.ForeignKey(Place, verbose_name='hasta', on_delete=models.CASCADE,
                                    related_name='routes_in')
    minutes = models.PositiveIntegerField('minutos de viaje')

    class Meta:
        verbose_name = 'camino'
        verbose_name_plural = 'caminos'
        constraints = [
            models.CheckConstraint(condition=~Q(origin=F('destination')), name='route_between_two_places'),
            models.UniqueConstraint(fields=['origin', 'destination'], name='route_unique_pair'),
        ]

    def __str__(self):
        return f'{self.origin} ↔ {self.destination}'

    def clean(self):
        for field in ('origin', 'destination'):
            place = getattr(self, field, None)
            if place is not None and place.is_container:
                raise ValidationError({field: 'Los caminos unen lugares concretos, no regiones ni reinos.'})


def _base_choices():
    return [('', '—'),
            ('Armas', [(k, w.name) for k, w in WEAPONS.items() if k != UNARMED]),
            ('Armaduras', [(k, a.name) for k, a in ARMORS.items()]),
            ('Escudos', [(k, s.name) for k, s in SHIELDS.items()])]


class Item(Translated):
    """Objeto del catálogo: lo que se lleva, se compra y se vende. Reutilizable en cualquier tienda.

    Las armas, armaduras y escudos sacan su mecánica (daño, CA) del reglamento (`base`); así se
    pueden crear variantes con nombre e imagen propios («Espada de Aldric», base espada larga).
    """

    class Kind(models.TextChoices):
        WEAPON = 'weapon', 'Arma'
        ARMOR = 'armor', 'Armadura'
        SHIELD = 'shield', 'Escudo'
        GEAR = 'gear', 'Equipo de aventura'
        CONSUMABLE = 'consumable', 'Consumible'
        TREASURE = 'treasure', 'Tesoro'

    slug = models.SlugField('clave', max_length=MAX_ID_LEN, unique=True)
    kind = models.CharField('tipo', max_length=20, choices=Kind.choices)
    base = models.CharField('mecánica del reglamento', max_length=30, blank=True, choices=_base_choices(),
                            help_text='Solo armas, armaduras y escudos: de qué entrada del manual saca el '
                                      'daño o la CA.')
    value = models.PositiveIntegerField(
        'valor (mc)', help_text='En monedas de cobre (1 mo = 100 mc, 1 mp = 10 mc). Es el precio si la tienda '
                                'no pone otro; al venderlo, el comerciante paga una parte.')
    image = models.ForeignKey(Asset, verbose_name='imagen', null=True, blank=True, on_delete=models.SET_NULL,
                              related_name='+')

    class Meta:
        verbose_name = 'objeto'
        verbose_name_plural = 'objetos'
        ordering = ['kind', 'name']

    @property
    def spec(self) -> ItemSpec:
        return ItemSpec(self.kind, self.value, self.base or None)

    @property
    def in_starter_pack(self) -> bool:
        return self.slug in PACK_SLUGS

    def clean(self):
        self._clean_locked_fields()
        if self.kind not in ITEM_KINDS:
            return  # ya lo señala el campo
        try:
            self.spec  # noqa: B018 - valida con las reglas del motor
        except ValueError:
            if self.kind in ('weapon', 'armor', 'shield'):
                raise ValidationError({'base': 'Elige la entrada del manual que corresponde a este tipo.'}) from None
            raise ValidationError({'base': 'Solo las armas, armaduras y escudos tienen mecánica.'}) from None
        if self.pk is not None and self.value is not None:
            floor = sell_price(self.value)
            cheap = ShopItem.objects.filter(item_id=self.pk, price__lt=floor).select_related('shop')
            if cheap:
                shops = ', '.join(f'{row.shop} ({row.price} mc)' for row in cheap)
                raise ValidationError({'value': (
                    f'Con este valor, un comerciante pagaría al comprarlo más de lo que cuesta en: {shops}. '
                    f'Sube antes esos precios (como mínimo {floor} mc).')})

    def _clean_locked_fields(self):
        """Lo que no se puede cambiar de un objeto ya en juego (E1, E2):

        - Su tipo y su mecánica, si algún héroe lo lleva puesto: el equipo le cambiaría a mitad de
          partida, o dejaría de poder llevarlo y sus turnos fallarían.
        - Su clave, su tipo y su mecánica, si está en los packs de inicio del manual: los héroes
          nuevos empezarían sin él o sin llevarlo puesto.
        """
        if self.pk is None:
            return
        before = Item.objects.filter(pk=self.pk).values('slug', 'kind', 'base').first()
        if before is None:
            return
        changed_mechanics = (self.kind, self.base) != (before['kind'], before['base'])
        errors = {}
        if before['slug'] in PACK_SLUGS:
            if self.slug != before['slug']:
                errors['slug'] = (f'Los packs de inicio del manual usan la clave «{before["slug"]}»: con otra, los '
                                  'héroes nuevos empezarían sin este objeto.')
            if changed_mechanics:
                errors['kind'] = ('Está en los packs de inicio del manual, que cuentan con este tipo y esta '
                                  'mecánica (de ellos sale lo que llevan puesto los héroes nuevos). Crea otro '
                                  'objeto con lo nuevo.')
        if changed_mechanics and 'kind' not in errors:
            worn = apps.get_model('game', 'InventoryItem').objects.filter(item_id=self.pk, equipped=True).count()
            if worn:
                errors['kind'] = (f'Lo llevan puesto {worn} héroe(s): cambiar su tipo o su mecánica les cambiaría '
                                  'el equipo a mitad de partida. Crea otro objeto con lo nuevo.')
        if errors:
            raise ValidationError(errors)


class Shop(Translated):
    """Comerciante de un lugar: lo que vende y si compra."""

    slug = models.SlugField('clave', max_length=MAX_ID_LEN, unique=True)
    place = models.ForeignKey(Place, verbose_name='lugar', on_delete=models.CASCADE, related_name='shops')
    buys = models.BooleanField('compra objetos', default=True)

    class Meta:
        verbose_name = 'tienda'
        verbose_name_plural = 'tiendas'
        ordering = ['name']

    def clean(self):
        if self.place_id and self.place.is_container:
            raise ValidationError({'place': 'Una tienda está en un lugar concreto, no en una región o un reino.'})


class ShopItem(models.Model):
    """Lo que vende una tienda. Las existencias son las de cada partida al empezar."""

    shop = models.ForeignKey(Shop, verbose_name='tienda', on_delete=models.CASCADE, related_name='stock')
    item = models.ForeignKey(Item, verbose_name='objeto', on_delete=models.PROTECT, related_name='+')
    price = models.PositiveIntegerField('precio (mc)', null=True, blank=True,
                                        help_text='Vacío: el valor del objeto.')
    stock = models.PositiveIntegerField('existencias', null=True, blank=True, help_text='Vacío: sin límite.')

    class Meta:
        verbose_name = 'artículo a la venta'
        verbose_name_plural = 'artículos a la venta'
        ordering = ['item__kind', 'item__name']
        constraints = [models.UniqueConstraint(fields=['shop', 'item'], name='shop_item_unique')]

    def __str__(self):
        return f'{self.item} ({self.shop})'

    @property
    def unit_price(self) -> int:
        """Lo que cobra: su precio o el valor del objeto, nunca por debajo de lo que paga un comerciante
        al venderlo (el motor aplica el mismo suelo al comprar)."""
        return buy_price(self.item.value if self.price is None else self.price, self.item.value)

    def clean(self):
        if self.price is None or self.item_id is None:
            return
        floor = sell_price(self.item.value)
        if self.price < floor:
            raise ValidationError({'price': (
                f'Como mínimo {floor} mc: es lo que paga un comerciante al comprarlo, y por menos el jugador '
                'ganaría dinero comprando y volviendo a vender.')})


class Scenario(Translated):
    """Punto de partida de una aventura. `Campaign.scenario` guarda su clave."""

    slug = models.SlugField('clave', max_length=50, unique=True)
    start = models.ForeignKey(Place, verbose_name='lugar de inicio', on_delete=models.PROTECT, related_name='+')

    class Meta:
        verbose_name = 'escenario'
        verbose_name_plural = 'escenarios'

    def clean(self):
        if self.start_id and self.start.is_container:
            raise ValidationError({'start': 'Se empieza en un lugar concreto, no en una región o un reino.'})
