"""Contenido del mundo, reutilizable entre partidas: imágenes, lugares y sus caminos, objetos,
comerciantes y escenarios (docs/mundo.md).

Lo crea y lo ajusta el administrador; las partidas solo lo leen. Lo que es de cada partida
(dónde está el héroe, qué lleva, qué ha comprado) vive en la app `game`.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from django.apps import apps
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils.translation import get_language, ngettext
from django.utils.translation import gettext as _

from engine.actions import MAX_ID_LEN
from engine.catalog import ARMORS, COMMON_PACK, SHIELDS, STARTER_PACKS, WEAPONS
from engine.character import UNARMED
from engine.economy import buy_price, sell_price
from engine.state import ITEM_KINDS, ItemSpec

# Claves de objeto que usan los packs de inicio del manual (engine/catalog.py).
PACK_SLUGS = frozenset(slug for pack in (COMMON_PACK, *STARTER_PACKS.values()) for slug, _ in pack)


def current_language() -> str:
    return (get_language() or 'es').split('-')[0]


def _campaigns() -> models.QuerySet:
    # Las partidas son de la app `game`; el contenido no la importa.
    return apps.get_model('game', 'Campaign').objects.all()


def new_campaign_scenario() -> str:
    """Clave del escenario en el que empiezan las partidas nuevas (`Campaign.scenario`). De momento
    el jugador no elige: es la misma para todas."""
    return apps.get_model('game', 'Campaign')._meta.get_field('scenario').get_default()


def name_key(name: str) -> str:
    """Para comparar nombres como los lee una persona: sin mayúsculas, tildes ni espacios de más
    («La  Posada» y «la posada» son el mismo nombre)."""
    text = unicodedata.normalize('NFKD', name or '').casefold()
    return ' '.join(''.join(char for char in text if not unicodedata.combining(char)).split())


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

    def repeated_names(self, others: models.QuerySet, message: str) -> dict[str, list[str]]:
        """Errores de `name` y `name_en` si alguno de `others` (sin contar este) ya se llama igual en
        ese idioma: en la partida, en las listas y en los desplegables no se distinguirían.
        `message` recibe el nombre que ya existe en `%(name)s`."""
        if self.pk is not None:
            others = others.exclude(pk=self.pk)
        rows = list(others.values_list('name', 'name_en'))
        errors = {}
        for index, field in enumerate(('name', 'name_en')):
            mine = name_key(getattr(self, field))
            clash = next((row[index] for row in rows if mine and name_key(row[index]) == mine), None)
            if clash:
                errors[field] = [message % {'name': clash}]
        return errors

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

    def clean(self):
        errors = {}
        if self.pk is not None and self.kind != self.Kind.MAP:
            used = Place.objects.filter(map_id=self.pk).order_by('name')
            if used:
                errors['kind'] = _(
                    'Es el mapa de: %(places)s. Quítaselo a esos lugares antes de cambiarle el tipo.'
                ) % {'places': ', '.join(place.name for place in used)}
        mine = name_key(self.title)
        same_kind = Asset.objects.filter(kind=self.kind).exclude(pk=self.pk).values_list('title', flat=True)
        clash = next((title for title in same_kind if mine and name_key(title) == mine), None)
        if clash:
            errors['title'] = _('Ya hay una imagen de este tipo llamada «%(name)s»: en los desplegables no se '
                                'distinguirían.') % {'name': clash}
        if errors:
            raise ValidationError(errors)

    def uses(self) -> dict[str, list]:
        """Dónde se usa: lugares que la tienen de mapa o de ilustración, y objetos."""
        return {
            'maps': list(Place.objects.filter(map_id=self.pk).order_by('name')),
            'images': list(Place.objects.filter(image_id=self.pk).order_by('name')),
            'items': list(Item.objects.filter(image_id=self.pk).order_by('name')),
        }

    @property
    def in_use(self) -> bool:
        return (Place.objects.filter(Q(map_id=self.pk) | Q(image_id=self.pk)).exists()
                or Item.objects.filter(image_id=self.pk).exists())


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
                errors['parent'] = _('Un lugar no puede estar dentro de sí mismo.')
            elif self.is_container and not self.parent.is_container:
                errors['parent'] = _('Una región o un reino solo puede estar dentro de otra región o reino.')
        values = (self.area_x, self.area_y, self.area_w, self.area_h)
        if any(v is not None for v in values):
            if any(v is None for v in values):
                errors['area_x'] = _('La zona necesita las cuatro medidas (x, y, ancho y alto) o ninguna.')
            elif self.parent is None or self.parent.map is None:
                errors['area_x'] = _('Para marcar la zona, el lugar de fuera tiene que tener mapa propio.')
            elif (self.area_w <= 0 or self.area_h <= 0
                  or self.area_x + self.area_w > 1.0001 or self.area_y + self.area_h > 1.0001):
                errors['area_x'] = _('La zona tiene que caber entera en el mapa (fracciones de 0 a 1).')
        for field, messages in self.repeated_names(
                Place.objects.filter(parent_id=self.parent_id),
                _('Ya hay un lugar llamado «%(name)s» en el mismo sitio: en la partida no se distinguirían.')).items():
            errors.setdefault(field, messages)
        if self.pk is not None and not errors:
            errors.update(self._clean_in_use())
        if errors:
            raise ValidationError(errors)

    def _saved(self) -> Place | None:
        return Place.objects.filter(pk=self.pk).select_related('parent').first() if self.pk else None

    def _clean_in_use(self) -> dict[str, str]:
        """Lo que no se puede cambiar de un lugar que ya se usa, porque rompería partidas en curso:

        - Pasar a región o reino si tiene tiendas, caminos o partidas, o si un escenario empieza en
          él: en una región o un reino no se puede estar, y sus caminos dejarían de contar.
        - Dejar de ser región o reino si dentro tiene otra región o reino.
        - Cualquier cambio (de tipo o de lugar de fuera) que deje sin ninguna salida un lugar donde
          hay partidas: el héroe no podría irse. Sin partidas se permite, y el taller avisa.
        """
        before = self._saved()
        if before is None:
            return {}
        if self.is_container and not before.is_container:
            uses = []
            if self.shops.exists():
                uses.append(_('tiene tiendas'))
            if Route.objects.filter(Q(origin_id=self.pk) | Q(destination_id=self.pk)).exists():
                uses.append(_('tiene caminos'))
            if Scenario.objects.filter(start_id=self.pk).exists():
                uses.append(_('un escenario empieza en él'))
            if _campaigns().filter(place_id=self.pk).exists():
                uses.append(_('hay partidas en él'))
            if uses:
                return {'kind': _('No puede pasar a región ni a reino: %(uses)s, y en una región o un reino no se '
                                  'puede estar.') % {'uses': ', '.join(uses)}}
        if not self.is_container and before.is_container and self.children.filter(kind__in=self.CONTAINERS).exists():
            return {'kind': _('Dentro tiene regiones o reinos, que solo pueden estar dentro de otra región o reino.')}
        busy = [place for place in self.left_without_exit() if _campaigns().filter(place_id=place.pk).exists()]
        if busy:
            field = 'parent' if self.parent_id != before.parent_id else 'kind'
            names = ', '.join(place.display_name for place in busy)
            return {field: _('Así, %(places)s se quedaría sin ninguna salida y hay partidas allí: el héroe no '
                             'podría irse. Añade antes un camino.') % {'places': names}}
        return {}

    def left_without_exit(self) -> list[Place]:
        """Los lugares que se quedarían sin ninguna salida si se guarda este como está ahora (con otro
        tipo o en otro lugar de fuera): él mismo, los de dentro y el lugar de fuera de antes. Se
        compara con lo guardado; uno que ya no tenía salida no cuenta."""
        before = self._saved()
        if before is None or (self.kind, self.parent_id) == (before.kind, before.parent_id):
            return []
        result = []
        if not self.is_container and not self.exits() and before.exits():
            result.append(self)
        if self.is_container and not before.is_container:
            # Con una región o un reino por fuera, los de dentro ya no salen a él.
            for child in self.children.exclude(kind__in=self.CONTAINERS):
                if not [place for place, _minutes in child.exits() if place.pk != self.pk]:
                    result.append(child)
        old_parent = before.parent
        if self.parent_id != before.parent_id and old_parent is not None and not old_parent.is_container:
            # El lugar de fuera de antes ya no puede entrar en este.
            if not [place for place, _minutes in old_parent.exits() if place.pk != self.pk]:
                result.append(old_parent)
        return result

    def stranded_by_delete(self) -> list[Place]:
        """Los lugares que se quedarían sin ninguna salida si se borra este: el de fuera (ya no puede
        entrar en él) y los del otro lado de sus caminos. Uno que ya no tenía salida no cuenta."""
        neighbours = [self.parent] if self.parent is not None and not self.parent.is_container else []
        routes = Route.objects.filter(Q(origin_id=self.pk) | Q(destination_id=self.pk)).select_related(
            'origin', 'destination')
        neighbours += [route.destination if route.origin_id == self.pk else route.origin for route in routes]
        result, seen = [], set()
        for place in neighbours:
            if place.pk not in seen and not [p for p, _minutes in place.exits() if p.pk != self.pk]:
                result.append(place)
            seen.add(place.pk)
        return result

    def delete_blockers(self) -> list[str]:
        """Por qué no se puede borrar (vacío: se puede). Se van con él sus caminos; lo demás hay que
        quitarlo antes, para no perder nada sin querer ni dejar a nadie atrapado."""
        reasons = []
        if inside := self.children.count():
            reasons.append(ngettext('Tiene %(n)s lugar dentro: bórralo o llévalo a otro sitio antes.',
                                    'Tiene %(n)s lugares dentro: bórralos o llévalos a otro sitio antes.',
                                    inside) % {'n': inside})
        if playing := _campaigns().filter(place_id=self.pk).count():
            reasons.append(ngettext('Hay %(n)s partida en él.', 'Hay %(n)s partidas en él.', playing) % {'n': playing})
        for scenario in Scenario.objects.filter(start_id=self.pk).order_by('name'):
            reasons.append(_('El escenario «%(name)s» empieza en él: elige antes otro lugar de inicio.')
                           % {'name': scenario.display_name})
        if shops := self.shops.count():
            reasons.append(ngettext('Tiene %(n)s tienda: bórrala o llévala a otro lugar antes.',
                                    'Tiene %(n)s tiendas: bórralas o llévalas a otro lugar antes.',
                                    shops) % {'n': shops})
        busy = [place for place in self.stranded_by_delete() if _campaigns().filter(place_id=place.pk).exists()]
        if busy:
            reasons.append(_('%(places)s se quedaría sin ninguna salida y hay partidas allí: añade antes otro '
                             'camino.') % {'places': ', '.join(place.display_name for place in busy)})
        return reasons

    def connections(self) -> list[Connection]:
        """Todas las maneras de ir de aquí a otro sitio, también las que no cuentan.

        Sin caminos, se puede entrar en lo que hay dentro y salir a lo de fuera (lo que marca
        `entry_minutes`). Para ir más lejos hacen falta caminos (`Route`). Las regiones y los reinos
        no cuentan: no se puede estar «en un reino», solo en un lugar concreto de él. Si hay dos
        maneras de llegar al mismo sitio, cuenta la más corta (con empate, la primera).
        """
        links: list[Connection] = []
        if self.parent is not None and not self.parent.is_container:
            links.append(Connection(Connection.OUT, self.parent, self.entry_minutes))
        for child in self.children.order_by('order', 'name'):
            if not child.is_container:
                links.append(Connection(Connection.IN, child, child.entry_minutes))
        routes = (Route.objects.filter(Q(origin=self) | Q(destination=self))
                  .select_related('origin', 'destination').order_by('minutes', 'pk'))
        for route in routes:
            other = route.destination if route.origin_id == self.pk else route.origin
            links.append(Connection(Connection.ROUTE, other, route.minutes, route))
        best: dict[int, int] = {}  # lugar -> índice de la manera que cuenta
        for index, link in enumerate(links):
            if link.place.pk == self.pk or link.place.is_container:
                continue
            known = best.get(link.place.pk)
            if known is None or link.minutes < links[known].minutes:
                best[link.place.pk] = index
        counted = set(best.values())
        return [Connection(link.kind, link.place, link.minutes, link.route, index in counted)
                for index, link in enumerate(links)]

    def exits(self) -> list[tuple[Place, int]]:
        """Lugares a los que se puede ir desde aquí y los minutos que se tarda: lo que el jugador
        ve en «Caminos» y lo único que el motor acepta para moverse (`connections`)."""
        return [(link.place, link.minutes) for link in self.connections() if link.counts]


@dataclass(frozen=True)
class Connection:
    """Una manera de ir de un lugar a otro: salir al de fuera, entrar en uno de dentro o un camino.
    `counts` es falso si no vale para moverse (hay otra más corta, o lleva a una región)."""

    OUT, IN, ROUTE = 'out', 'in', 'route'

    kind: str
    place: Place
    minutes: int
    route: Route | None = None
    counts: bool = True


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
        origin, destination = getattr(self, 'origin', None), getattr(self, 'destination', None)
        for field, place in (('origin', origin), ('destination', destination)):
            if place is not None and place.is_container:
                raise ValidationError({field: _('Los caminos unen lugares concretos, no regiones ni reinos.')})
        if origin is None or destination is None:
            return
        if origin.pk == destination.pk:
            raise ValidationError({'destination': _('Un camino une dos lugares distintos.')})
        if origin.parent_id == destination.pk or destination.parent_id == origin.pk:
            raise ValidationError({'destination': _(
                'No hace falta un camino: entre un lugar y el de fuera ya se va con sus «minutos para entrar o '
                'salir».')})
        twins = Route.objects.filter(Q(origin=origin, destination=destination)
                                     | Q(origin=destination, destination=origin)).exclude(pk=self.pk)
        if twins.exists():
            raise ValidationError({'destination': _(
                'Ya hay un camino entre %(a)s y %(b)s, y se recorre en los dos sentidos.') % {
                'a': origin.display_name, 'b': destination.display_name}})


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
        errors = self.repeated_names(Item.objects.all(), _(
            'Ya hay un objeto llamado «%(name)s»: en las tiendas y en la bolsa no se distinguirían.'))
        try:
            self._clean_rules()
        except ValidationError as error:
            error.update_error_dict(errors)
        if errors:
            raise ValidationError(errors)

    def _clean_rules(self):
        """Que el tipo y la mecánica encajen (lo comprueba el motor) y que el valor no deje ninguna
        tienda por debajo de lo que paga un comerciante (E5)."""
        if self.kind not in ITEM_KINDS:
            return  # ya lo señala el campo
        try:
            # Valida con las reglas del motor. Sin valor (ya lo señala su campo), se comprueba solo la
            # mecánica: si no, el error de la mecánica saldría aunque esté bien elegida.
            ItemSpec(self.kind, 0 if self.value is None else self.value, self.base or None)
        except ValueError:
            if self.kind in ('weapon', 'armor', 'shield'):
                raise ValidationError({'base': _('Elige la entrada del manual que corresponde a este tipo.')}) from None
            raise ValidationError({'base': _('Solo las armas, armaduras y escudos tienen mecánica.')}) from None
        if self.pk is not None and self.value is not None:
            floor = sell_price(self.value)
            cheap = ShopItem.objects.filter(item_id=self.pk, price__lt=floor).select_related('shop')
            if cheap:
                shops = ', '.join(f'{row.shop.display_name} ({row.price} mc)' for row in cheap)
                raise ValidationError({'value': _(
                    'Con este valor, un comerciante pagaría al comprarlo más de lo que cuesta en: %(shops)s. '
                    'Sube antes esos precios (como mínimo %(floor)s mc).') % {'shops': shops, 'floor': floor}})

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
                errors['slug'] = _('Los packs de inicio del manual usan la clave «%(slug)s»: con otra, los '
                                   'héroes nuevos empezarían sin este objeto.') % {'slug': before['slug']}
            if changed_mechanics:
                errors['kind'] = _('Está en los packs de inicio del manual, que cuentan con este tipo y esta '
                                   'mecánica (de ellos sale lo que llevan puesto los héroes nuevos). Crea otro '
                                   'objeto con lo nuevo.')
        if changed_mechanics and 'kind' not in errors:
            worn = apps.get_model('game', 'InventoryItem').objects.filter(item_id=self.pk, equipped=True).count()
            if worn:
                errors['kind'] = _('Lo llevan puesto %(n)s héroe(s): cambiar su tipo o su mecánica les cambiaría '
                                   'el equipo a mitad de partida. Crea otro objeto con lo nuevo.') % {'n': worn}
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
        errors = {}
        if self.place_id:
            if self.place.is_container:
                errors['place'] = [_('Una tienda está en un lugar concreto, no en una región o un reino.')]
            errors.update(self.repeated_names(Shop.objects.filter(place_id=self.place_id), _(
                'Ya hay una tienda llamada «%(name)s» en este lugar: en la partida no se distinguirían.')))
        if errors:
            raise ValidationError(errors)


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
            raise ValidationError({'price': _(
                'Como mínimo %(floor)s mc: es lo que paga un comerciante al comprarlo, y por menos el jugador '
                'ganaría dinero comprando y volviendo a vender.') % {'floor': floor}})


class Scenario(Translated):
    """Punto de partida de una aventura. `Campaign.scenario` guarda su clave: con ella, una partida
    sin lugar encuentra dónde empezar (game/world_state.py)."""

    slug = models.SlugField('clave', max_length=50, unique=True)
    start = models.ForeignKey(Place, verbose_name='lugar de inicio', on_delete=models.PROTECT, related_name='+')

    class Meta:
        verbose_name = 'escenario'
        verbose_name_plural = 'escenarios'

    def campaigns(self) -> models.QuerySet:
        return _campaigns().filter(scenario=self.slug)

    @property
    def for_new_campaigns(self) -> bool:
        return self.slug == new_campaign_scenario()

    def clean(self):
        errors = {}
        if self.start_id and self.start.is_container:
            errors['start'] = [_('Se empieza en un lugar concreto, no en una región o un reino.')]
        errors.update(self.repeated_names(Scenario.objects.all(), _(
            'Ya hay un escenario llamado «%(name)s»: al elegirlo no se distinguirían.')))
        before = Scenario.objects.filter(pk=self.pk).first() if self.pk else None
        sought = before is not None and (before.for_new_campaigns or before.campaigns().exists())
        if sought and self.slug != before.slug:
            errors['slug'] = [_('Las partidas lo buscan por su clave, «%(slug)s»: no se puede cambiar mientras '
                                'alguna sea de este escenario o las nuevas empiecen en él.') % {'slug': before.slug}]
        if errors:
            raise ValidationError(errors)

    def delete_blockers(self) -> list[str]:
        """Por qué no se puede borrar (vacío: se puede): las partidas lo buscan por su clave."""
        reasons = []
        if self.for_new_campaigns:
            reasons.append(_('Las partidas nuevas empiezan en él.'))
        if playing := self.campaigns().count():
            reasons.append(ngettext('Hay %(n)s partida de este escenario.', 'Hay %(n)s partidas de este escenario.',
                                    playing) % {'n': playing})
        return reasons
