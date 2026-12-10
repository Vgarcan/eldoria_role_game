"""Contenido del mundo: lugares y sus caminos, recortes de mapa, catálogo de objetos y tiendas."""
import shutil
import tempfile
from io import BytesIO, StringIO
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation
from PIL import Image

from engine.catalog import COMMON_PACK, STARTER_KITS, STARTER_PACKS
from engine.economy import gold
from engine.state import ITEM_KINDS

from .maps import CROP_ASPECT, _crop, map_view
from .models import Asset, Item, Place, Route, Scenario, Shop, ShopItem, name_key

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

    def test_un_camino_no_repite_otro_ni_lo_que_ya_une_dentro_y_fuera(self):
        def errors(route):
            with self.assertRaises(ValidationError) as caught:
                route.full_clean()
            return caught.exception.message_dict

        # Los caminos van en los dos sentidos: el del bosque a la villa ya existe.
        self.assertIn('Ya hay un camino entre Bosque y Villa',
                      errors(Route(origin=self.forest, destination=self.village, minutes=30))['destination'][0])
        self.assertIn('Ya hay un camino', errors(Route(origin=self.village, destination=self.forest, minutes=30))
                      ['destination'][0])
        # Entre un lugar y el de fuera ya se va con sus minutos para entrar o salir.
        for route in (Route(origin=self.inn, destination=self.village, minutes=1),
                      Route(origin=self.village, destination=self.inn, minutes=1)):
            self.assertIn('No hace falta un camino', errors(route)['destination'][0])
        self.assertIn('dos lugares distintos', errors(Route(origin=self.forest, destination=self.forest, minutes=1))
                      ['destination'][0])
        Route(origin=self.inn, destination=self.forest, minutes=50).full_clean()  # esto sí vale
        existing = Route.objects.get(origin=self.village, destination=self.forest)
        existing.minutes = 40
        existing.full_clean()  # cambiar los minutos de uno que ya existe no lo choca consigo mismo

    def test_todas_las_maneras_de_salir_y_cual_cuenta(self):
        """`connections` enseña también lo que no cuenta; `exits` (lo del juego) se queda con lo que sí."""
        Route.objects.create(origin=self.village, destination=self.inn, minutes=10)  # antiguo: hoy no se admite
        links = [(link.kind, link.place.slug, link.minutes, link.counts) for link in self.village.connections()]
        self.assertEqual(links, [('in', 'posada', 2, True), ('route', 'posada', 10, False),
                                 ('route', 'bosque', 45, True)])  # el reino de fuera no está: no es un sitio
        self.assertEqual(self.exits(self.village), {'posada': 2, 'bosque': 45})
        self.assertEqual({(p.slug, m) for p, m in self.village.exits()},
                         {(link.place.slug, link.minutes) for link in self.village.connections() if link.counts})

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
        # La zona (160, 80, 80, 40) con medio tamaño de margen por cada lado pide 160×80; se
        # ensancha hasta la proporción de la pantalla (80 × 2,4 = 192), centrada en la zona.
        self.assertEqual((round(x), round(y), round(w), round(h)), (104, 60, 192, 80))
        self.assertTrue(view.markers[0].here)

    def test_lo_de_dentro_sin_zona_usa_la_del_primero_que_la_tenga(self):
        self.assertEqual(map_view(self.cellar).markers[0].place, self.inn)

    def test_el_recorte_no_se_sale_del_mapa(self):
        corner = place('esquina', parent=self.village, area_x=0.0, area_y=0.0, area_w=0.05, area_h=0.05)
        x, y, w, h = map_view(corner).box
        self.assertGreaterEqual(min(x, y), 0)
        self.assertLessEqual(x + w, 400)
        self.assertGreaterEqual(w, 400 * 0.3)  # como poco un trozo que se reconozca

    def test_la_zona_aqui_se_ve_entera(self):
        """F2: el recorte ya tiene la proporción con que se pinta, así que la pantalla no corta
        nada; si el mapa no da para ella, la caja sigue conteniendo la zona entera."""
        css = Path(settings.BASE_DIR, 'static/css/components/place-map.css').read_text(encoding='utf-8')
        self.assertIn(f'.place-map--crop svg {{ aspect-ratio: {CROP_ASPECT}; }}', css)
        cases = (  # (ancho y alto del mapa, zona, ¿cabe la proporción?): el mapa de ejemplo…
            (397, 137, (0.34, 0.36, 0.22, 0.6), True), (397, 137, (0.78, 0.48, 0.15, 0.4), True),
            (400, 200, (0.0, 0.0, 0.05, 0.05), True), (400, 200, (0.9, 0.8, 0.1, 0.2), True),
            (300, 900, (0.4, 0.1, 0.2, 0.7), False),  # mapa muy alto: no cabe en 2,4
        )
        for width, height, area, fits in cases:
            x, y, w, h = _crop(area, width, height)
            zx, zy, zw, zh = area[0] * width, area[1] * height, area[2] * width, area[3] * height
            with self.subTest(map=(width, height), area=area):
                self.assertTrue(x >= 0 and y >= 0 and x + w <= width + 1e-6 and y + h <= height + 1e-6)
                self.assertTrue(x <= zx + 1e-6 and y <= zy + 1e-6 and zx + zw <= x + w + 1e-6
                                and zy + zh <= y + h + 1e-6)
                if fits:
                    self.assertAlmostEqual(w / h, CROP_ASPECT, places=6)

    def test_sin_mapas_no_hay_vista(self):
        self.assertIsNone(map_view(place('suelto', Place.Kind.WILDERNESS)))
        self.assertIsNone(map_view(None))

    def test_la_vista_previa_del_admin_dibuja_las_zonas(self):
        """B2: la ficha de un lugar con mapa propio, o con zona en el de fuera, se abre y marca la zona."""
        self.client.force_login(get_user_model().objects.create_superuser('admin', 'admin@example.com', 'x'))
        for p, colour in ((self.village, '#f1c40f'), (self.inn, '#c0392b')):  # rojo: «aquí»
            with self.subTest(place=p.slug):
                page = self.client.get(reverse('admin:world_place_change', args=[p.pk]))
                self.assertContains(page, '<rect', count=1)
                self.assertContains(page, f'stroke="{colour}"')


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


class PackItemTests(TestCase):
    """E1: los objetos de los packs de inicio no cambian de clave, tipo ni mecánica, ni se borran:
    los héroes nuevos los reciben por su clave y se ponen lo que dice su mecánica."""

    def test_no_cambian_de_clave_tipo_ni_mecanica(self):
        for slug, field, value, error_field in (('cuerda', 'slug', 'soga', 'slug'),
                                                ('cuerda', 'kind', 'treasure', 'kind'),
                                                ('espada_larga', 'base', 'mandoble', 'kind')):
            item = Item.objects.get(slug=slug)
            setattr(item, field, value)
            with self.subTest(slug=slug, field=field), self.assertRaises(ValidationError) as error:
                item.full_clean()
            self.assertIn('packs de inicio', error.exception.message_dict[error_field][0])

    def test_el_nombre_la_descripcion_y_el_valor_si(self):
        item = Item.objects.get(slug='cuerda')
        item.name, item.name_en, item.value = 'Cuerda de cáñamo', 'Hemp rope', item.value + 5
        item.full_clean()

    def test_el_admin_no_los_borra(self):
        self.client.force_login(get_user_model().objects.create_superuser('admin', 'admin@example.com', 'x'))
        rope = Item.objects.get(slug='cuerda')
        url = reverse('admin:world_item_delete', args=[rope.pk])
        self.assertContains(self.client.get(url), 'pack de inicio del manual')
        self.client.post(url, {'post': 'yes'})
        self.client.post(reverse('admin:world_item_changelist'),
                         {'action': 'delete_selected', '_selected_action': [rope.pk], 'post': 'yes'})
        self.assertTrue(Item.objects.filter(slug='cuerda').exists())
        mine = Item.objects.create(slug='piedra_rara', name='Piedra rara', kind='treasure', value=10)
        self.client.post(reverse('admin:world_item_delete', args=[mine.pk]), {'post': 'yes'})
        self.assertFalse(Item.objects.filter(pk=mine.pk).exists())  # los demás sí se borran


class ShopPriceTests(TestCase):
    """E5: ningún precio de tienda por debajo de lo que paga un comerciante, o comprar y volver a
    vender daría dinero sin fin."""

    def setUp(self):
        self.shop = Shop.objects.create(slug='tienda', name='Tienda', place=place('posada'))
        self.sword = Item.objects.get(slug='mandoble')  # vale 50 mo: al venderlo pagan 25

    def test_el_admin_no_deja_poner_un_precio_menor(self):
        with self.assertRaises(ValidationError) as error:
            ShopItem(shop=self.shop, item=self.sword, price=gold(5)).full_clean()
        self.assertIn('Como mínimo 2500 mc', error.exception.message_dict['price'][0])
        ShopItem(shop=self.shop, item=self.sword, price=gold(25)).full_clean()
        ShopItem(shop=self.shop, item=self.sword).full_clean()  # sin precio: el valor

    def test_ni_subir_el_valor_por_encima_de_lo_que_cobra_una_tienda(self):
        ShopItem.objects.create(shop=self.shop, item=self.sword, price=gold(30))
        self.sword.value = gold(80)  # pagarían 40 mo
        with self.assertRaises(ValidationError) as error:
            self.sword.full_clean()
        self.assertIn('Tienda (3000 mc)', error.exception.message_dict['value'][0])
        self.sword.value = gold(60)
        self.sword.full_clean()

    def test_un_precio_bajo_guardado_sin_el_admin_se_cobra_al_minimo(self):
        row = ShopItem.objects.create(shop=self.shop, item=self.sword, price=gold(5))
        self.assertEqual(row.unit_price, gold(25))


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


class MoneyFieldTests(TestCase):
    """El dinero se escribe en monedas (mo, mp, mc) y se guarda en cobre."""

    def form(self, data, required=True):
        from django import forms

        from .forms import MoneyField

        class Form(forms.Form):
            money = MoneyField(required=required)

        return Form(data)

    def test_monedas_a_cobre_y_vuelta(self):
        form = self.form({'money_mo': '15', 'money_mp': '', 'money_mc': '3'})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data['money'], 1503)
        from .forms import MoneyWidget
        self.assertEqual(MoneyWidget().decompress(1523), [15, 2, 3])
        self.assertEqual(MoneyWidget().decompress(None), [None, None, None])

    def test_vacio_negativo_y_demasiado(self):
        self.assertFalse(self.form({'money_mo': '', 'money_mp': '', 'money_mc': ''}).is_valid())
        optional = self.form({'money_mo': '', 'money_mp': '', 'money_mc': ''}, required=False)
        self.assertTrue(optional.is_valid())
        self.assertIsNone(optional.cleaned_data['money'])  # en una tienda: «el valor del objeto»
        self.assertFalse(self.form({'money_mo': '-1', 'money_mp': '', 'money_mc': ''}).is_valid())
        too_much = self.form({'money_mo': '30000000', 'money_mp': '', 'money_mc': ''})
        self.assertFalse(too_much.is_valid())
        self.assertIn('Es demasiado dinero.', str(too_much.errors))


class ContentInUseTests(TestCase):
    """Las reglas que protegen las partidas y los nombres están en el modelo: valen también en el admin."""

    def setUp(self):
        self.village = Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa')
        self.inn = Place.objects.create(slug='posada', kind=Place.Kind.STRUCTURE, name='Posada', parent=self.village)

    def test_los_nombres_se_comparan_como_los_lee_una_persona(self):
        self.assertEqual(name_key('  La   POSÁDA '), 'la posada')
        self.assertEqual(name_key(''), '')

    def test_un_lugar_con_un_escenario_no_pasa_a_reino(self):
        Scenario.objects.create(slug='prueba', name='Prueba', start=self.village)
        self.village.kind = Place.Kind.KINGDOM
        with self.assertRaisesMessage(ValidationError, 'un escenario empieza en él'):
            self.village.full_clean()

    def test_un_lugar_puede_cambiar_de_nombre_sin_chocar_consigo_mismo(self):
        self.inn.name = 'POSADA'
        self.inn.full_clean()  # es ella misma: no cuenta como repetido
        twin = Place(slug='posada_2', kind=Place.Kind.STRUCTURE, name='posada', parent=self.village)
        with self.assertRaisesMessage(ValidationError, 'Ya hay un lugar llamado «Posada»'):
            twin.full_clean()

    def test_un_objeto_repetido_tambien_avisa_de_sus_otros_errores(self):
        item = Item(slug='otra', kind='weapon', base='', value=100, name='Espada larga')
        with self.assertRaises(ValidationError) as caught:
            item.full_clean()
        self.assertIn('name', caught.exception.message_dict)
        self.assertIn('base', caught.exception.message_dict)
