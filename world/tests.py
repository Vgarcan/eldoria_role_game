"""Contenido del mundo: lugares y sus caminos, recortes de mapa, catálogo de objetos y tiendas."""
import shutil
import tempfile
from io import BytesIO, StringIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import translation
from PIL import Image

from engine.catalog import COMMON_PACK, STARTER_KITS, STARTER_PACKS
from engine.state import ITEM_KINDS

from .maps import map_view
from .models import Asset, Item, Place, Route, Scenario, Shop

MEDIA = tempfile.mkdtemp(prefix='eldoria-media-')


def image_file(width=400, height=200, name='mapa.png'):
    buffer = BytesIO()
    Image.new('RGB', (width, height), (120, 90, 40)).save(buffer, format='PNG')
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')


def place(slug, kind=Place.Kind.STRUCTURE, **fields):
    return Place.objects.create(slug=slug, kind=kind, name=fields.pop('name', slug.capitalize()), **fields)


@override_settings(MEDIA_ROOT=MEDIA)
class MediaTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def make_map(self, width=400, height=200):
        return Asset.objects.create(title='Mapa', kind=Asset.Kind.MAP, file=image_file(width, height))


class PlaceTests(MediaTestCase):
    def setUp(self):
        self.peninsula = place('eldoria', Place.Kind.REGION, map=self.make_map())
        self.kingdom = place('norte', Place.Kind.KINGDOM, parent=self.peninsula)
        self.village = place('villa', Place.Kind.SETTLEMENT, parent=self.kingdom, map=self.make_map())
        self.inn = place('posada', parent=self.village, entry_minutes=2,
                         area_x=0.4, area_y=0.4, area_w=0.2, area_h=0.2)
        self.cellar = place('bodega', Place.Kind.ROOM, parent=self.inn, entry_minutes=1)
        self.forest = place('bosque', Place.Kind.WILDERNESS, parent=self.kingdom)
        Route.objects.create(origin=self.village, destination=self.forest, minutes=45)

    def exits(self, p):
        return {other.slug: minutes for other, minutes in p.exits()}

    def test_se_entra_en_lo_de_dentro_se_sale_a_lo_de_fuera_y_se_viaja_por_caminos(self):
        self.assertEqual(self.exits(self.village), {'posada': 2, 'bosque': 45})  # el reino no cuenta
        self.assertEqual(self.exits(self.inn), {'villa': 2, 'bodega': 1})
        self.assertEqual(self.exits(self.cellar), {'posada': 1})
        self.assertEqual(self.exits(self.forest), {'villa': 45})  # los caminos van en los dos sentidos

    def test_ancestros(self):
        self.assertEqual([p.slug for p in self.cellar.ancestors()], ['posada', 'villa', 'norte', 'eldoria'])

    def test_sin_ilustracion_propia_usa_la_del_primer_lugar_de_fuera(self):
        picture = Asset.objects.create(title='Posada', kind=Asset.Kind.ILLUSTRATION, file=image_file(40, 20))
        self.inn.image = picture
        self.inn.save()
        self.assertEqual(self.cellar.illustration, picture)
        self.assertEqual(self.inn.illustration, picture)
        self.assertIsNone(self.village.illustration)

    def test_un_lugar_no_puede_estar_dentro_de_si_mismo(self):
        self.village.parent = self.cellar
        with self.assertRaises(ValidationError):
            self.village.full_clean()

    def test_los_reinos_no_van_dentro_de_un_pueblo(self):
        with self.assertRaises(ValidationError):
            Place(slug='otro', kind=Place.Kind.KINGDOM, name='Otro', parent=self.village).full_clean()

    def test_la_zona_necesita_mapa_fuera_y_caber_en_el(self):
        no_map = Place(slug='x', kind=Place.Kind.STRUCTURE, name='X', parent=self.forest,
                       area_x=0.1, area_y=0.1, area_w=0.1, area_h=0.1)
        with self.assertRaises(ValidationError):
            no_map.full_clean()
        outside = Place(slug='y', kind=Place.Kind.STRUCTURE, name='Y', parent=self.village,
                        area_x=0.9, area_y=0.1, area_w=0.2, area_h=0.1)
        with self.assertRaises(ValidationError):
            outside.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():  # también lo impide la base de datos
            place('z', parent=self.village, area_x=0.9, area_y=0.1, area_w=0.2, area_h=0.1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            place('w', parent=self.village, area_x=0.5, area_y=None, area_w=0.2, area_h=0.1)

    def test_los_caminos_unen_dos_lugares_concretos(self):
        with self.assertRaises(ValidationError):
            Route(origin=self.village, destination=self.kingdom, minutes=5).full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Route.objects.create(origin=self.forest, destination=self.forest, minutes=5)

    def test_nombres_en_el_idioma_de_la_pagina(self):
        self.inn.name_en = 'Inn'
        with translation.override('en'):
            self.assertEqual(self.inn.display_name, 'Inn')
            self.assertEqual(self.village.display_name, 'Villa')  # sin traducción: el español
        with translation.override('es'):
            self.assertEqual(self.inn.display_name, 'Posada')


class MapViewTests(MediaTestCase):
    def setUp(self):
        self.village = place('villa', Place.Kind.SETTLEMENT, map=self.make_map(400, 200))
        self.inn = place('posada', parent=self.village, area_x=0.4, area_y=0.4, area_w=0.2, area_h=0.2)
        self.cellar = place('bodega', Place.Kind.ROOM, parent=self.inn)

    def test_con_mapa_propio_se_ve_entero_con_lo_de_dentro(self):
        view = map_view(self.village)
        self.assertFalse(view.is_crop)
        self.assertEqual(view.viewbox, '0.0 0.0 400.0 200.0')
        self.assertEqual([(m.place.slug, m.x, m.y, m.width, m.height) for m in view.markers],
                         [('posada', 160, 80, 80, 40)])

    def test_sin_mapa_propio_el_recorte_del_de_fuera(self):
        view = map_view(self.inn)
        self.assertTrue(view.is_crop)
        self.assertEqual(view.owner, self.village)
        x, y, w, h = view.box
        # La zona (160, 80, 80, 40) con medio tamaño de margen por cada lado: 160×80 centrada.
        self.assertEqual((round(x), round(y), round(w), round(h)), (120, 60, 160, 80))
        self.assertTrue(view.markers[0].here)

    def test_lo_de_dentro_sin_zona_usa_la_del_primero_que_la_tenga(self):
        self.assertEqual(map_view(self.cellar).markers[0].place, self.inn)

    def test_el_recorte_no_se_sale_del_mapa(self):
        corner = place('esquina', parent=self.village, area_x=0.0, area_y=0.0, area_w=0.05, area_h=0.05)
        x, y, w, h = map_view(corner).box
        self.assertGreaterEqual(min(x, y), 0)
        self.assertLessEqual(x + w, 400)
        self.assertGreaterEqual(w, 400 * 0.3)  # como poco un trozo que se reconozca

    def test_sin_mapas_no_hay_vista(self):
        self.assertIsNone(map_view(place('suelto', Place.Kind.WILDERNESS)))
        self.assertIsNone(map_view(None))


class CatalogTests(TestCase):
    def test_tipos_de_objeto_iguales_que_en_el_motor(self):
        self.assertEqual(tuple(Item.Kind.values), ITEM_KINDS)

    def test_el_catalogo_inicial_tiene_todo_lo_de_los_packs(self):
        """Las claves de los packs del manual están sembradas (migración 0002) y su mecánica es válida."""
        needed = {slug for pack in (COMMON_PACK, *STARTER_PACKS.values()) for slug, _ in pack}
        items = Item.objects.in_bulk(needed, field_name='slug')
        self.assertEqual(set(items), needed)
        for item in Item.objects.all():
            item.spec  # noqa: B018 - lanza si la mecánica no es válida
        for cls, kit in STARTER_KITS.items():  # lo que lleva puesto está en su pack
            pack = {items[slug].base for slug, _ in STARTER_PACKS[cls]}
            for base in (kit.armor, kit.shield, kit.weapon):
                if base:
                    self.assertIn(base, pack, cls)

    def test_la_mecanica_la_valida_el_motor(self):
        with self.assertRaises(ValidationError):
            Item(slug='espada_rara', name='Rara', kind='weapon', base='', value=10).full_clean()
        with self.assertRaises(ValidationError):
            Item(slug='cuerda_rara', name='Rara', kind='gear', base='daga', value=10).full_clean()
        Item(slug='espada_de_aldric', name='Espada de Aldric', kind='weapon', base='espada_larga', value=1).full_clean()


class DemoWorldTests(MediaTestCase):
    def test_el_mundo_de_ejemplo_se_puede_crear_dos_veces(self):
        for _ in range(2):
            call_command('seed_world_demo', stdout=StringIO())
        self.assertEqual(Place.objects.count(), 4)
        self.assertEqual(Asset.objects.count(), 3)
        start = Scenario.objects.get(slug='villa_del_roble').start
        self.assertEqual({p.slug for p, _ in start.exits()},
                         {'posada_del_roble', 'almacen_del_roble', 'bosque_del_roble'})
        self.assertTrue(Shop.objects.get(slug='almacen_ejemplo').stock.exists())
        self.assertTrue(map_view(Place.objects.get(slug='posada_del_roble')).is_crop)
