"""Mundo de EJEMPLO para desarrollar y probar: un pueblo con su mapa, una posada y un almacén
dentro, y un bosque a un camino de distancia. Usa las imágenes del POC.

No es el trasfondo de la aventura: todo lleva «(Ejemplo)» y se cambia o se borra desde el
administrador. Se puede ejecutar varias veces: actualiza lo que ya existe y no duplica nada.
"""
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction

from world.models import Asset, Item, Place, Route, Scenario, Shop, ShopItem

STATIC = Path(settings.BASE_DIR) / 'static' / 'imgs' / 'scenes'
EXAMPLE = '(Ejemplo) '

SUPPLIES = ['mochila', 'manta', 'antorcha', 'yesca_pedernal', 'cuerda', 'cantimplora', 'raciones',
            'daga', 'espada_corta', 'arco_corto', 'lanza', 'armadura_cuero', 'escudo_pequeno']


class Command(BaseCommand):
    help = 'Crea o actualiza un mundo de ejemplo (Villa del Roble con posada, almacén y bosque).'

    def asset(self, title: str, kind: str, filename: str) -> Asset:
        asset = Asset.objects.filter(title=title).first() or Asset(title=title, kind=kind)
        asset.kind, asset.credit = kind, 'Ilustración del prototipo (docs/poc)'
        if not asset.file:
            with (STATIC / filename).open('rb') as handle:
                asset.file.save(filename, File(handle), save=False)
        asset.save()
        return asset

    def place(self, slug: str, **fields) -> Place:
        place, _ = Place.objects.update_or_create(slug=slug, defaults=fields)
        place.full_clean()
        return place

    @transaction.atomic
    def handle(self, *args, **options):
        village_map = self.asset('Mapa de Villa del Roble (ejemplo)', Asset.Kind.MAP, 'mapa-villa-del-roble.webp')
        outside = self.asset('Villa del Roble desde fuera (ejemplo)', Asset.Kind.ILLUSTRATION, 'exterior.webp')
        tavern = self.asset('Posada por dentro (ejemplo)', Asset.Kind.ILLUSTRATION, 'taberna.webp')

        village = self.place(
            'villa_del_roble', kind=Place.Kind.SETTLEMENT, parent=None, map=village_map, image=outside,
            name='Villa del Roble', name_en='Oak Village',
            description=EXAMPLE + 'Un pueblo de casas de madera alrededor de un roble enorme, junto al río.',
            description_en='(Example) A village of timber houses around a huge oak, by the river.')
        self.place(
            'posada_del_roble', kind=Place.Kind.STRUCTURE, parent=village, image=tavern, entry_minutes=2,
            area_x=0.34, area_y=0.36, area_w=0.22, area_h=0.6, order=1,
            name='La posada del Roble', name_en='The Oak Inn',
            description=EXAMPLE + 'Huele a pan y a leña. Junto al fuego, unos parroquianos hablan en voz baja.',
            description_en='(Example) It smells of bread and firewood. By the hearth, a few regulars talk quietly.')
        store = self.place(
            'almacen_del_roble', kind=Place.Kind.STRUCTURE, parent=village, entry_minutes=2,
            area_x=0.78, area_y=0.48, area_w=0.15, area_h=0.4, order=2,
            name='Almacén de suministros', name_en='Supply store',
            description=EXAMPLE + 'Estantes hasta el techo con cuerdas, mantas y faroles.',
            description_en='(Example) Shelves up to the ceiling with ropes, blankets and lanterns.')
        forest = self.place(
            'bosque_del_roble', kind=Place.Kind.WILDERNESS, parent=None,
            name='Bosque cercano', name_en='Nearby forest',
            description=EXAMPLE + 'Los árboles se cierran sobre el sendero y apenas se oye el río.',
            description_en='(Example) The trees close in over the path and the river can barely be heard.')
        Route.objects.update_or_create(origin=village, destination=forest, defaults={'minutes': 45})

        shop, _ = Shop.objects.update_or_create(slug='almacen_ejemplo', defaults={
            'place': store, 'buys': True, 'name': 'Almacén de Berta', 'name_en': "Berta's store",
            'description': EXAMPLE + 'La dueña te mira por encima de las gafas.',
            'description_en': '(Example) The owner looks at you over her glasses.'})
        items = Item.objects.in_bulk(SUPPLIES, field_name='slug')
        for slug in SUPPLIES:
            if slug in items:
                unlimited = items[slug].kind in ('gear', 'consumable')  # el equipo de combate, 2 de cada
                ShopItem.objects.get_or_create(shop=shop, item=items[slug],
                                               defaults={'stock': None if unlimited else 2})

        Scenario.objects.update_or_create(slug='villa_del_roble', defaults={
            'start': village, 'name': 'Villa del Roble', 'name_en': 'Oak Village',
            'description': EXAMPLE + 'Escenario de prueba.'})
        self.stdout.write(self.style.SUCCESS(
            'Mundo de ejemplo listo: Villa del Roble (posada, almacén) y el bosque. '
            'Las partidas del escenario «villa_del_roble» empiezan en el pueblo.'))
