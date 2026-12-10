"""Lo que falta por revisar en el contenido del mundo: la lista del inicio del taller.

No son errores (el juego funciona igual), sino huecos que el autor querrá rellenar. Cada revisión
dice qué pasa en la partida si se queda así.
"""
from collections import defaultdict
from dataclasses import dataclass, field

from django.db.models import Count
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from world.models import Asset, Item, Place, Scenario, Shop, name_key, new_campaign_scenario

from .access import can


@dataclass(frozen=True)
class Review:
    code: str
    title: str
    consequence: str
    entries: list[tuple[str, str]] = field(default_factory=list)  # (nombre, enlace para arreglarlo)


def _place_link(place: Place, part: str = '') -> tuple[str, str]:
    url = reverse('taller:place_edit', args=[place.slug])
    return place.display_name, f'{url}#{part}' if part else url


def _shop_link(shop: Shop, part: str = '') -> tuple[str, str]:
    url = reverse('taller:shop_edit', args=[shop.slug])
    return shop.display_name, f'{url}#{part}' if part else url


def _item_link(item: Item) -> tuple[str, str]:
    return item.display_name, reverse('taller:item_edit', args=[item.slug])


def _untranslated(content) -> bool:
    return not content.name_en or bool(content.description and not content.description_en)


def _repeated(rows, group) -> list:
    """Los que comparten nombre (sin mayúsculas, tildes ni espacios de más) dentro de su grupo."""
    seen = defaultdict(list)
    for row in rows:
        seen[(group(row), name_key(row.name))].append(row)
    return [row for same in seen.values() if len(same) > 1 for row in same]


def pending_reviews(user=None) -> list[Review]:
    """Solo las revisiones con algo pendiente, en orden de importancia para el jugador. Con `user`,
    solo las de lo que puede ver (quien solo lleva las imágenes no ve los nombres de los lugares)."""
    allowed = (lambda perm: True) if user is None else (lambda perm: can(user, perm))
    see_places, see_shops = allowed('world.view_place'), allowed('world.view_shop')
    see_items, see_assets = allowed('world.view_item'), allowed('world.view_asset')
    places = list(Place.objects.select_related('parent', 'parent__map', 'image').order_by('name')) if see_places else []
    reachable = [place for place in places if not place.is_container]
    used_assets = (set(Place.objects.values_list('map_id', flat=True))
                   | set(Place.objects.values_list('image_id', flat=True))
                   | set(Item.objects.values_list('image_id', flat=True)))
    shops = list(Shop.objects.annotate(articles=Count('stock')).order_by('name')) if see_shops else []
    items = list(Item.objects.order_by('name')) if see_items else []
    unused = list(Asset.objects.exclude(pk__in=used_assets - {None}).order_by('title')) if see_assets else []
    default = new_campaign_scenario()
    no_start = allowed('world.view_scenario') and not Scenario.objects.filter(slug=default).exists()
    reviews = [
        Review('start', _('Las partidas nuevas no tienen dónde empezar'),
               _('No existe su escenario: empiezan sin lugar, solo con la imagen fija, y no pueden moverse ni '
                 'comerciar. Créalo con esta clave.'),
               [(f'«{default}»', reverse('taller:scenario_list'))] if no_start else []),
        Review('exits', _('Lugares sin salida'),
               _('No se puede ir a ellos ni salir de ellos: añade un camino o ponlos dentro de otro lugar.'),
               [_place_link(p, 'caminos') for p in reachable if not p.exits()]),
        Review('zone', _('Lugares sin zona en el mapa'),
               _('El lugar de fuera tiene mapa, pero en la partida no se verá dónde están.'),
               [_place_link(p) for p in places if p.parent and p.parent.map_id and not p.has_area]),
        Review('zone_lost', _('Zonas en un mapa que ya no está'),
               _('Al lugar de fuera se le quitó el mapa: no se ve dónde están. Al guardar su ficha, la zona '
                 'se quita; o dale otro mapa al de fuera.'),
               [_place_link(p) for p in places if p.has_area and (p.parent is None or not p.parent.map_id)]),
        Review('repeated', _('Nombres repetidos'),
               _('En el mismo sitio, en la misma tienda o en el catálogo, dos con el mismo nombre: en la partida '
                 'no se distinguen. Cambia uno.'),
               [_place_link(p) for p in _repeated(places, lambda p: p.parent_id)]
               + [_shop_link(s) for s in _repeated(shops, lambda s: s.place_id)]
               + [_item_link(i) for i in _repeated(items, lambda i: None)]),
        Review('image', _('Lugares sin ilustración'),
               _('Ni propia ni del lugar de fuera: el chat usará la imagen del escenario.'),
               [_place_link(p) for p in reachable if p.illustration is None]),
        Review('shop_empty', _('Tiendas sin nada a la venta'),
               _('En la partida se puede entrar, pero no hay nada que comprar.'),
               [_shop_link(s, 'articulos') for s in shops if not s.articles]),
        Review('english', _('Sin traducir al inglés'),
               _('Quien juegue en inglés verá estos textos en español.'),
               [_place_link(p) for p in places if _untranslated(p)]
               + [_shop_link(s) for s in shops if _untranslated(s)]
               + [_item_link(i) for i in items if _untranslated(i)]),
        Review('unused', _('Imágenes sin usar'),
               _('No pasa nada en el juego; quizá sobran.'),
               [(asset.title, reverse('taller:asset_edit', args=[asset.pk])) for asset in unused]),
    ]
    return [review for review in reviews if review.entries]
