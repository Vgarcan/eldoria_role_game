"""Taller del autor: quién entra, lo pendiente del inicio, lugares con su zona en el mapa, caminos,
imágenes, objetos, tiendas, escenarios y borrar lugares."""
import shutil
import tempfile
from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from game.models import InventoryItem
from game.test_turns import make_game
from world.models import Asset, Item, Place, Route, Scenario, Shop, ShopItem

User = get_user_model()


def upload(size=(400, 200), fmt='PNG', name='mapa.png', exif=None):
    buffer = BytesIO()
    image = Image.new('RGB', size, (120, 90, 40))
    image.save(buffer, fmt, **({'exif': exif} if exif is not None else {}))
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f'image/{fmt.lower()}')


def stored_image(title='Mapa', kind=Asset.Kind.MAP, size=(400, 200)):
    """Una imagen ya en la biblioteca (sin pasar por el formulario)."""
    buffer = BytesIO()
    Image.new('RGB', size, (10, 20, 30)).save(buffer, 'WEBP')
    # Como lo guarda el formulario: se asigna el contenido y se guarda (así Django lee sus medidas).
    asset = Asset(title=title, kind=kind, file=ContentFile(buffer.getvalue(), name='prueba.webp'))
    asset.save()
    return asset


AUTHOR_PERMS = ('view_place', 'change_place', 'add_place', 'view_asset', 'change_asset', 'add_asset', 'delete_asset',
                'add_route', 'change_route', 'delete_route', 'view_item', 'add_item', 'change_item', 'delete_item',
                'view_shop', 'add_shop', 'change_shop', 'delete_shop', 'add_shopitem', 'change_shopitem',
                'delete_shopitem', 'delete_place', 'view_scenario', 'add_scenario', 'change_scenario',
                'delete_scenario')


def author(username='autora', perms=AUTHOR_PERMS):
    """Una cuenta normal (sin `is_staff`) con un grupo de autores: así se da acceso al taller."""
    user = User.objects.create_user(username, f'{username}@example.com', 'x')
    group = Group.objects.create(name=f'Autores {username}')
    group.permissions.set(Permission.objects.filter(content_type__app_label='world', codename__in=perms))
    user.groups.add(group)
    return user


class TallerTestCase(TestCase):
    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=media)
        override.enable()
        self.addCleanup(override.disable)
        self.user = author()
        self.client.force_login(self.user)


class AccessTests(TallerTestCase):
    URLS = ('taller:home', 'taller:place_list', 'taller:place_create', 'taller:asset_list', 'taller:asset_create',
            'taller:item_list', 'taller:item_create', 'taller:shop_list', 'taller:shop_create',
            'taller:scenario_list', 'taller:scenario_create')

    def test_sin_sesion_lleva_al_login(self):
        self.client.logout()
        for name in self.URLS:
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse('account_login'), response['Location'])

    def test_un_jugador_sin_permisos_no_lo_ve(self):
        self.client.force_login(User.objects.create_user('jugador', 'j@example.com', 'x'))
        for name in self.URLS:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 404)
        self.assertNotContains(self.client.get(reverse('main:landing')), reverse('taller:home'))

    def test_con_permisos_entra_sin_ser_del_equipo(self):
        """El acceso es por permisos, no por `is_staff`: abre la puerta a autores que no administran."""
        self.assertFalse(self.user.is_staff)
        for name in self.URLS:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.assertContains(self.client.get(reverse('main:landing')), f'href="{reverse("taller:home")}"')

    def test_solo_ver_no_deja_editar(self):
        self.client.force_login(author('lectora', perms=('view_place', 'view_asset')))
        place = Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa')
        self.assertEqual(self.client.get(reverse('taller:place_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('taller:place_edit', args=[place.slug])).status_code, 404)
        self.assertEqual(self.client.post(reverse('taller:place_create'), {'name': 'X'}).status_code, 404)
        self.assertEqual(self.client.get(reverse('taller:asset_create')).status_code, 404)

    def test_el_superusuario_lo_puede_todo(self):
        self.client.force_login(User.objects.create_superuser('admin', 'admin@example.com', 'x'))
        for name in self.URLS:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)


class HomeTests(TallerTestCase):
    def test_lo_pendiente_de_revisar(self):
        island = stored_image('Mapa de la isla')
        stored_image('Retrato suelto', kind=Asset.Kind.PORTRAIT)
        region = Place.objects.create(slug='isla', kind=Place.Kind.REGION, name='Isla', name_en='Isle', map=island)
        Place.objects.create(slug='puerto', kind=Place.Kind.SETTLEMENT, name='Puerto', name_en='Port',
                             parent=region, image=island)
        Place.objects.create(slug='faro', kind=Place.Kind.WILDERNESS, name='Faro', description='Un faro.')
        html = self.client.get(reverse('taller:home')).content.decode()
        # El faro está fuera de todo y sin caminos: no se puede llegar ni salir.
        self.assertIn('Lugares sin salida', html)
        self.assertRegex(html, r'(?s)id="revisar-exits".*?Faro')
        # El puerto está dentro de un lugar con mapa, pero sin zona.
        self.assertRegex(html, r'(?s)id="revisar-zone".*?Puerto')
        self.assertRegex(html, r'(?s)id="revisar-image".*?Faro')
        self.assertRegex(html, r'(?s)id="revisar-english".*?Faro')
        self.assertRegex(html, r'(?s)id="revisar-unused".*?Retrato suelto')
        self.assertNotRegex(html, r'(?s)id="revisar-unused".*?Mapa de la isla')

    def test_un_mundo_vacio_solo_echa_en_falta_donde_empezar(self):
        html = self.client.get(reverse('taller:home')).content.decode()
        self.assertEqual(html.count('class="taller-review__group"'), 1)
        self.assertIn('id="revisar-start"', html)

    def test_sin_nada_pendiente(self):
        self.client.force_login(author('objetos', perms=('view_item', 'change_item')))
        self.assertContains(self.client.get(reverse('taller:home')), 'Nada pendiente')


class PlaceTests(TallerTestCase):
    def setUp(self):
        super().setUp()
        self.village_map = stored_image('Mapa de la villa', size=(400, 200))
        self.village = Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa',
                                            map=self.village_map)

    def post_place(self, place=None, **data):
        payload = {'name': 'Posada', 'kind': 'structure', 'parent': self.village.pk, 'entry_minutes': 2,
                   'order': 0, 'zone_parent': 'villa', **data}
        url = reverse('taller:place_edit', args=[place.slug]) if place else reverse('taller:place_create')
        return self.client.post(url, payload)

    def test_el_arbol_enseña_lo_de_dentro_debajo(self):
        Place.objects.create(slug='posada', kind=Place.Kind.STRUCTURE, name='Posada', parent=self.village)
        html = self.client.get(reverse('taller:place_list')).content.decode()
        self.assertLess(html.index('>Villa<'), html.index('>Posada<'))
        self.assertIn('style="--depth: 1"', html)
        self.assertIn(f'{reverse("taller:place_create")}?dentro=villa', html)

    def test_crear_un_lugar_dentro_con_su_zona(self):
        form = self.client.get(reverse('taller:place_create') + '?dentro=villa')
        self.assertContains(form, 'data-zone-editor')
        self.assertContains(form, 'name="zone_parent" value="villa"')
        response = self.post_place(name='La posada del Roble', area_x='0.25', area_y='0.5', area_w='0.2',
                                   area_h='0.3')
        inn = Place.objects.get(name='La posada del Roble')
        self.assertRedirects(response, reverse('taller:place_edit', args=['la_posada_del_roble']))
        self.assertEqual(inn.parent, self.village)
        self.assertEqual(inn.area, (0.25, 0.5, 0.2, 0.3))
        # La ficha enseña cómo se verá en la partida: el recorte del mapa de la villa.
        self.assertContains(self.client.get(reverse('taller:place_edit', args=[inn.slug])), 'place-map--crop')

    def test_la_clave_no_se_repite_y_luego_no_cambia(self):
        self.post_place(name='Posada')
        self.post_place(name='Posada', parent='')  # en otro sitio se repite el nombre, pero no la clave
        self.assertEqual(sorted(Place.objects.filter(name='Posada').values_list('slug', flat=True)),
                         ['posada', 'posada_2'])
        taken = self.post_place(name='Otra', slug='posada')
        self.assertContains(taken, 'Ya hay un lugar con esa clave.')
        inn = Place.objects.get(slug='posada')
        self.post_place(inn, name='Posada nueva', slug='otra_clave')
        inn.refresh_from_db()
        self.assertEqual((inn.slug, inn.name), ('posada', 'Posada nueva'))

    def test_las_reglas_del_lugar_son_las_del_modelo(self):
        outside = self.post_place(area_x='0.9', area_y='0.5', area_w='0.2', area_h='0.3')
        self.assertContains(outside, 'La zona tiene que caber entera en el mapa')
        half = self.post_place(area_x='0.1', area_y='', area_w='0.2', area_h='0.3')
        self.assertContains(half, 'La zona necesita las cuatro medidas')
        kingdom = self.post_place(kind='kingdom', parent=self.village.pk)
        self.assertContains(kingdom, 'Una región o un reino solo puede estar dentro de otra región o reino.')
        self.assertFalse(Place.objects.filter(name='Posada').exists())

    def test_no_puede_quedar_dentro_de_si_mismo(self):
        inn = Place.objects.create(slug='posada', kind=Place.Kind.STRUCTURE, name='Posada', parent=self.village)
        form = self.client.get(reverse('taller:place_edit', args=['villa'])).content.decode()
        self.assertNotIn(f'<option value="{inn.pk}"', form)  # ni ella misma ni lo de dentro
        response = self.client.post(reverse('taller:place_edit', args=['villa']), {
            'name': 'Villa', 'kind': 'settlement', 'parent': inn.pk, 'entry_minutes': 5, 'order': 0})
        self.assertEqual(response.status_code, 200)
        self.village.refresh_from_db()
        self.assertIsNone(self.village.parent)

    def test_al_cambiar_de_lugar_de_fuera_la_zona_vieja_se_quita(self):
        """La zona es una fracción del mapa en que se dibujó: en otro mapa no significa nada."""
        inn = Place.objects.create(slug='posada', kind=Place.Kind.STRUCTURE, name='Posada', parent=self.village,
                                   area_x=0.1, area_y=0.1, area_w=0.2, area_h=0.2)
        town = Place.objects.create(slug='ciudad', kind=Place.Kind.SETTLEMENT, name='Ciudad',
                                    map=stored_image('Mapa de la ciudad'))
        response = self.post_place(inn, parent=town.pk, area_x='0.1', area_y='0.1', area_w='0.2', area_h='0.2')
        self.assertRedirects(response, reverse('taller:place_edit', args=['posada']), fetch_redirect_response=False)
        inn.refresh_from_db()
        self.assertEqual(inn.parent, town)
        self.assertIsNone(inn.area)
        self.assertContains(self.client.get(response['Location']), 'márcala en el mapa nuevo')

    def test_quitar_la_zona(self):
        inn = Place.objects.create(slug='posada', kind=Place.Kind.STRUCTURE, name='Posada', parent=self.village,
                                   area_x=0.1, area_y=0.1, area_w=0.2, area_h=0.2)
        self.post_place(inn, area_x='', area_y='', area_w='', area_h='')
        inn.refresh_from_db()
        self.assertIsNone(inn.area)

    def test_el_editor_enseña_las_zonas_de_los_demas(self):
        Place.objects.create(slug='almacen', kind=Place.Kind.STRUCTURE, name='Almacén', parent=self.village,
                             area_x=0.5, area_y=0.25, area_w=0.25, area_h=0.5)
        html = self.client.get(reverse('taller:place_create') + '?dentro=villa').content.decode()
        # En píxeles del mapa (400 × 200).
        self.assertIn('<rect x="200.0" y="50.0" width="100.0" height="100.0"/>', html)
        # Está en la mitad derecha: su nombre se alinea a su borde derecho para no salirse del mapa.
        self.assertIn('<text x="300.0" text-anchor="end" dx="-4" y="50.0"', html)
        self.assertIn('>Almacén</text>', html)

    def test_sin_mapa_fuera_no_hay_editor(self):
        forest = Place.objects.create(slug='bosque', kind=Place.Kind.WILDERNESS, name='Bosque')
        html = self.client.get(reverse('taller:place_create') + '?dentro=bosque').content.decode()
        self.assertNotIn('data-zone-editor', html)
        self.assertIn('no tiene mapa propio', html)
        self.post_place(name='Claro', kind='wilderness', parent=forest.pk, zone_parent='')
        self.assertTrue(Place.objects.filter(name='Claro', parent=forest).exists())

    def test_en_ingles(self):
        self.user.language = 'en'
        self.user.save()
        html = self.client.get(reverse('taller:place_create') + '?dentro=villa').content.decode()
        self.assertIn('Its area on the map', html)
        self.assertIn('Building', html)  # tipos de lugar traducidos
        error = self.post_place(area_x='0.9', area_y='0.5', area_w='0.2', area_h='0.3')
        self.assertContains(error, 'The area has to fit entirely on the map')


class AssetTests(TallerTestCase):
    def test_subir_una_imagen_la_recodifica(self):
        exif = Image.Exif()
        exif[0x010F] = 'Cámara de prueba'  # metadato que no debe sobrevivir
        response = self.client.post(reverse('taller:asset_create'), {
            'title': 'Mapa del puerto', 'kind': 'map', 'credit': '',
            'file': upload(size=(5000, 2500), fmt='JPEG', name='puerto.jpg', exif=exif)})
        asset = Asset.objects.get(title='Mapa del puerto')
        self.assertRedirects(response, reverse('taller:asset_edit', args=[asset.pk]))
        self.assertTrue(asset.file.name.endswith('.webp'))
        self.assertEqual((asset.width, asset.height), (4096, 2048))  # reducida, sin recortar
        with Image.open(asset.file.path) as stored:
            self.assertEqual(stored.format, 'WEBP')
            self.assertEqual(len(stored.getexif()), 0)

    def test_rechaza_lo_que_no_es_una_imagen_admitida(self):
        svg = SimpleUploadedFile('mapa.svg', b'<svg xmlns="http://www.w3.org/2000/svg"></svg>',
                                 content_type='image/svg+xml')
        for name, file in (('svg', svg), ('bmp', upload(fmt='BMP', name='mapa.bmp'))):
            with self.subTest(name=name):
                response = self.client.post(reverse('taller:asset_create'),
                                            {'title': 'X', 'kind': 'map', 'file': file})
                self.assertEqual(response.status_code, 200)
        self.assertFalse(Asset.objects.exists())

    def test_la_biblioteca_filtra_por_tipo(self):
        stored_image('Mapa grande')
        stored_image('Cara de Berta', kind=Asset.Kind.PORTRAIT)
        html = self.client.get(reverse('taller:asset_list') + '?tipo=portrait').content.decode()
        self.assertIn('Cara de Berta', html)
        self.assertNotIn('Mapa grande', html)

    def test_dice_donde_se_usa_y_solo_borra_lo_que_no_se_usa(self):
        used = stored_image('Mapa de la villa')
        Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa', map=used)
        page = self.client.get(reverse('taller:asset_edit', args=[used.pk]))
        self.assertContains(page, 'Mapa de')
        self.assertNotContains(page, 'Borrar imagen')
        refused = self.client.post(reverse('taller:asset_delete', args=[used.pk]), follow=True)
        self.assertContains(refused, 'Esta imagen se usa')
        self.assertTrue(Asset.objects.filter(pk=used.pk).exists())

        spare = stored_image('Sobrante', kind=Asset.Kind.ILLUSTRATION)
        path = spare.file.path
        self.client.post(reverse('taller:asset_delete', args=[spare.pk]))
        self.assertFalse(Asset.objects.filter(pk=spare.pk).exists())
        with self.assertRaises(FileNotFoundError):
            open(path, 'rb').close()

    def test_un_mapa_en_uso_no_cambia_de_tipo(self):
        used = stored_image('Mapa de la villa')
        Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa', map=used)
        response = self.client.post(reverse('taller:asset_edit', args=[used.pk]),
                                    {'title': 'Mapa de la villa', 'kind': 'illustration', 'credit': ''})
        self.assertContains(response, 'Es el mapa de: Villa.')
        used.refresh_from_db()
        self.assertEqual(used.kind, Asset.Kind.MAP)

    def test_la_imagen_de_un_objeto_tambien_cuenta_como_uso(self):
        art = stored_image('Cuerda', kind=Asset.Kind.ITEM)
        Item.objects.filter(slug='cuerda').update(image=art)
        self.assertTrue(art.in_use)
        self.assertContains(self.client.get(reverse('taller:asset_edit', args=[art.pk])), 'Imagen del objeto')


class AdminSharesTheRulesTests(TallerTestCase):
    def test_el_admin_tambien_recodifica_las_imagenes(self):
        self.client.force_login(User.objects.create_superuser('admin', 'admin@example.com', 'x'))
        self.client.post(reverse('admin:world_asset_add'), {
            'title': 'Desde el admin', 'kind': 'illustration', 'credit': '',
            'file': upload(size=(300, 300), fmt='PNG', name='algo.png')})
        asset = Asset.objects.get(title='Desde el admin')
        self.assertTrue(asset.file.name.endswith('.webp'))

    def test_el_admin_tampoco_deja_repetir_un_camino_al_reves(self):
        self.client.force_login(User.objects.create_superuser('admin', 'admin@example.com', 'x'))
        village = Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa')
        forest = Place.objects.create(slug='bosque', kind=Place.Kind.WILDERNESS, name='Bosque')
        Route.objects.create(origin=village, destination=forest, minutes=45)
        response = self.client.post(reverse('admin:world_route_add'),
                                    {'origin': forest.pk, 'destination': village.pk, 'minutes': 30})
        self.assertContains(response, 'Ya hay un camino entre Bosque y Villa')
        self.assertEqual(Route.objects.count(), 1)


class RouteTests(TallerTestCase):
    """Los caminos de un lugar, en su ficha: lo mismo que verá el jugador en «Caminos»."""

    def setUp(self):
        super().setUp()
        self.village = Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa')
        self.inn = Place.objects.create(slug='posada', kind=Place.Kind.STRUCTURE, name='Posada',
                                        parent=self.village, entry_minutes=2)
        self.forest = Place.objects.create(slug='bosque', kind=Place.Kind.WILDERNESS, name='Bosque')
        self.route = Route.objects.create(origin=self.village, destination=self.forest, minutes=45)

    def page(self, place):
        return self.client.get(reverse('taller:place_edit', args=[place.slug])).content.decode()

    def section(self, html):
        """Solo el panel de caminos."""
        return html[html.index('id="caminos"'):html.index('id="titulo-dentro"')]

    def test_la_ficha_enseña_adonde_se_puede_ir(self):
        panel = self.section(self.page(self.village))
        self.assertRegex(panel, r'(?s)>Posada</a>.*?Dentro.*?2 min')
        self.assertRegex(panel, r'(?s)>Bosque</a>.*?Camino.*?45 min')
        self.assertIn(f'action="{reverse("taller:route_edit", args=[self.route.pk])}#caminos"', panel)
        # Desde el otro extremo se ve el mismo camino: se recorre en los dos sentidos.
        self.assertRegex(self.section(self.page(self.forest)), r'(?s)>Villa</a>.*?Camino.*?45 min')
        self.assertRegex(self.section(self.page(self.inn)), r'(?s)>Villa</a>.*?Lugar de fuera.*?2 min')
        self.assertRegex(self.client.get(reverse('taller:home')).content.decode(), r'<b>1</b>\s*caminos')

    def test_el_destino_se_elige_entre_lo_que_falta_por_unir(self):
        cave = Place.objects.create(slug='cueva', kind=Place.Kind.WILDERNESS, name='Cueva', parent=self.forest)
        Place.objects.create(slug='norte', kind=Place.Kind.KINGDOM, name='Norte')
        html = self.section(self.page(self.village))
        select = html[html.index('name="destination"'):html.index('</select>')]
        # Ni ella misma, ni lo de dentro, ni lo que ya tiene camino, ni un reino.
        self.assertEqual(select.count('<option value="'), 2)  # «elige» y la cueva
        self.assertIn(f'<optgroup label="Bosque">\n  <option value="{cave.pk}">Cueva', select)

    def test_añadir_un_camino(self):
        cave = Place.objects.create(slug='cueva', kind=Place.Kind.WILDERNESS, name='Cueva', parent=self.forest)
        response = self.client.post(reverse('taller:route_create', args=['villa']),
                                    {'destination': cave.pk, 'minutes': 90})
        self.assertRedirects(response, reverse('taller:place_edit', args=['villa']) + '#caminos',
                             fetch_redirect_response=False)
        self.assertTrue(Route.objects.filter(origin=self.village, destination=cave, minutes=90).exists())
        page = self.client.get(response['Location']).content.decode()
        self.assertIn('Camino añadido: Villa ↔ Cueva.', page)
        self.assertRegex(self.section(page), r'(?s)>Cueva</a>.*?1 h 30 min')

    def test_un_camino_mal_puesto_vuelve_a_la_ficha_con_el_error(self):
        Place.objects.create(slug='cueva', kind=Place.Kind.WILDERNESS, name='Cueva')
        response = self.client.post(reverse('taller:route_create', args=['villa']),
                                    {'destination': self.inn.pk, 'minutes': 5})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Esa opción no está entre las disponibles')  # lo de dentro no se ofrece
        empty = self.client.post(reverse('taller:route_create', args=['posada']), {'destination': '', 'minutes': ''})
        self.assertContains(empty, 'Este campo es obligatorio', count=2)
        # La ficha de la posada sigue guardando en su sitio, aunque la dirección sea la del camino.
        self.assertContains(empty, f'action="{reverse("taller:place_edit", args=["posada"])}"')
        self.assertEqual(Route.objects.count(), 1)

    def test_cambiar_los_minutos_desde_cualquiera_de_los_dos_lados(self):
        url = reverse('taller:route_edit', args=[self.route.pk])
        response = self.client.post(url, {'minutes': 30, 'desde': 'bosque'})
        self.assertRedirects(response, reverse('taller:place_edit', args=['bosque']) + '#caminos',
                             fetch_redirect_response=False)
        self.route.refresh_from_db()
        self.assertEqual(self.route.minutes, 30)
        wrong = self.client.post(url, {'minutes': -5, 'desde': 'bosque'})
        self.assertEqual(wrong.status_code, 200)
        self.assertRegex(wrong.content.decode(), rf'<input [^>]*value="-5"[^>]*aria-invalid="true"[^>]*'
                                                 rf'id="id_camino_{self.route.pk}_minutes"')
        self.route.refresh_from_db()
        self.assertEqual(self.route.minutes, 30)

    def test_un_camino_antiguo_que_ya_no_vale_se_ve_y_se_puede_quitar(self):
        """Antes se podía poner un camino entre un lugar y el de fuera: no cuenta y no se puede editar,
        pero se ve (con el porqué) y se quita."""
        old = Route.objects.create(origin=self.village, destination=self.inn, minutes=10)
        panel = self.section(self.page(self.village))
        self.assertIn('No cuenta: hay una manera más corta de llegar ahí.', panel)
        response = self.client.post(reverse('taller:route_edit', args=[old.pk]), {'minutes': 1, 'desde': 'villa'})
        self.assertContains(response, 'No hace falta un camino')  # arriba del formulario, no un error 500
        self.client.post(reverse('taller:route_delete', args=[old.pk]), {'desde': 'villa'})
        self.assertFalse(Route.objects.filter(pk=old.pk).exists())

    def test_quitar_un_camino_avisa_si_un_lugar_se_queda_sin_salida(self):
        response = self.client.post(reverse('taller:route_delete', args=[self.route.pk]), {'desde': 'villa'},
                                    follow=True)
        self.assertRedirects(response, reverse('taller:place_edit', args=['villa']) + '#caminos')
        self.assertFalse(Route.objects.exists())
        panel = self.section(response.content.decode())  # el aviso sale en el panel al que vuelve la página
        self.assertIn('Camino quitado: Villa ↔ Bosque.', panel)
        self.assertIn('Bosque se ha quedado sin salida', panel)
        self.assertNotContains(response, 'Villa se ha quedado sin salida')  # aún puede entrar en la posada

    def test_cada_cosa_pide_su_permiso(self):
        self.client.force_login(author('sin_caminos', perms=('view_place', 'change_place')))
        panel = self.section(self.page(self.village))
        self.assertIn('45 min', panel)  # ver sí
        self.assertNotIn('route_create', panel)
        self.assertNotIn('Camino nuevo', panel)
        self.assertNotIn('Quitar', panel)
        self.assertNotIn('name="minutes"', panel)
        for url, data in ((reverse('taller:route_create', args=['villa']), {'destination': self.inn.pk, 'minutes': 1}),
                          (reverse('taller:route_edit', args=[self.route.pk]), {'minutes': 1}),
                          (reverse('taller:route_delete', args=[self.route.pk]), {})):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url, data).status_code, 404)
        self.assertEqual(Route.objects.get().minutes, 45)

    def test_solo_por_post(self):
        self.assertEqual(self.client.get(reverse('taller:route_delete', args=[self.route.pk])).status_code, 405)
        self.assertTrue(Route.objects.exists())

    def test_guardar_el_lugar_no_toca_sus_caminos(self):
        self.client.post(reverse('taller:place_edit', args=['villa']), {
            'name': 'Villa del Roble', 'kind': 'settlement', 'entry_minutes': 5, 'order': 0})
        self.assertTrue(Route.objects.filter(origin=self.village, destination=self.forest).exists())

    def test_lugares_sin_salida_llevan_a_sus_caminos(self):
        Place.objects.create(slug='faro', kind=Place.Kind.WILDERNESS, name='Faro')
        html = self.client.get(reverse('taller:home')).content.decode()
        self.assertIn(f'href="{reverse("taller:place_edit", args=["faro"])}#caminos"', html)

    def test_en_ingles(self):
        self.user.language = 'en'
        self.user.save()
        panel = self.section(self.page(self.village))
        self.assertIn('New path', panel)
        self.assertIn('Inside', panel)


class ItemTests(TallerTestCase):
    """El catálogo de objetos (lo cargó la migración world 0002) y las reglas E1 de lo que está en juego."""

    def post_item(self, item=None, **data):
        payload = {'name': 'Espada de Aldric', 'kind': 'weapon', 'base': 'espada_larga', 'value_mo': '20',
                   'value_mp': '5', 'value_mc': '', **data}
        url = reverse('taller:item_edit', args=[item.slug]) if item else reverse('taller:item_create')
        return self.client.post(url, payload)

    def test_el_catalogo_filtra_por_tipo_y_dice_que_es_cada_cosa(self):
        html = self.client.get(reverse('taller:item_list') + '?tipo=weapon').content.decode()
        self.assertIn('Espada larga', html)
        self.assertIn('1d8', html)  # la mecánica del manual
        self.assertIn('Pack de inicio', html)
        self.assertNotIn('Cuerda', html)

    def test_crear_un_objeto_con_su_valor_en_monedas(self):
        response = self.post_item()
        item = Item.objects.get(name='Espada de Aldric')
        self.assertRedirects(response, reverse('taller:item_edit', args=['espada_de_aldric']))
        self.assertEqual((item.kind, item.base, item.value), ('weapon', 'espada_larga', 2050))
        page = self.client.get(response['Location']).content.decode()
        self.assertIn('name="value_mo" value="20"', page)  # se vuelve a enseñar en monedas
        self.assertIn('name="value_mp" value="5"', page)

    def test_las_reglas_del_objeto_son_las_del_modelo(self):
        self.assertContains(self.post_item(base=''), 'Elige la entrada del manual que corresponde a este tipo.')
        self.assertContains(self.post_item(kind='gear', base='malla'), 'Solo las armas, armaduras y escudos')
        self.assertContains(self.post_item(value_mo='', value_mp=''), 'Este campo es obligatorio')
        self.assertFalse(Item.objects.filter(name='Espada de Aldric').exists())

    def test_lo_de_los_packs_de_inicio_sale_bloqueado(self):
        rope = Item.objects.get(slug='cuerda')
        page = self.client.get(reverse('taller:item_edit', args=['cuerda'])).content.decode()
        self.assertIn('Está en los packs de inicio del manual', page)
        self.assertRegex(page, r'<select name="kind"[^>]*disabled')
        self.post_item(rope, name='Cuerda de cáñamo', kind='treasure', base='', value_mo='', value_mp='2')
        rope.refresh_from_db()
        self.assertEqual((rope.name, rope.kind, rope.value), ('Cuerda de cáñamo', 'gear', 20))  # el tipo, igual
        self.assertContains(self.client.get(reverse('taller:item_edit', args=['cuerda'])), 'No se puede borrar')
        self.client.post(reverse('taller:item_delete', args=['cuerda']))
        self.assertTrue(Item.objects.filter(slug='cuerda').exists())

    def test_lo_que_alguien_lleva_puesto_sale_bloqueado(self):
        hero = make_game(User.objects.create_user('jugadora', 'j@example.com', 'x'), weapon='').hero
        self.post_item()
        sword = Item.objects.get(slug='espada_de_aldric')
        InventoryItem.objects.create(hero=hero, item=sword, equipped=True)
        page = self.client.get(reverse('taller:item_edit', args=[sword.slug])).content.decode()
        self.assertIn('Lo llevan puesto 1 héroe(s)', page)
        self.assertIn('Lo lleva 1 héroe.', page)
        self.post_item(sword, base='mandoble')
        sword.refresh_from_db()
        self.assertEqual(sword.base, 'espada_larga')

    def test_solo_se_borra_lo_que_nadie_usa(self):
        self.post_item()
        sword = Item.objects.get(slug='espada_de_aldric')
        village = Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa')
        shop = Shop.objects.create(slug='herreria', name='Herrería', place=village)
        row = ShopItem.objects.create(shop=shop, item=sword)
        refused = self.client.post(reverse('taller:item_delete', args=[sword.slug]), follow=True)
        self.assertContains(refused, 'Se vende en alguna tienda')
        self.assertContains(refused, 'Herrería')  # «Dónde se vende»
        row.delete()
        response = self.client.post(reverse('taller:item_delete', args=[sword.slug]))
        self.assertRedirects(response, reverse('taller:item_list'))
        self.assertFalse(Item.objects.filter(slug='espada_de_aldric').exists())

    def test_cada_cosa_pide_su_permiso(self):
        self.client.force_login(author('lectora', perms=('view_item',)))
        self.assertEqual(self.client.get(reverse('taller:item_list')).status_code, 200)
        self.assertEqual(self.client.get(reverse('taller:item_edit', args=['cuerda'])).status_code, 404)
        self.assertEqual(self.post_item().status_code, 404)

    def test_en_ingles(self):
        self.user.language = 'en'
        self.user.save()
        html = self.client.get(reverse('taller:item_create')).content.decode()
        self.assertIn('Manual mechanics', html)
        self.assertIn('Longsword · 1d10', html)  # nombres del manual traducidos, con su mecánica
        self.assertIn('>gp</label>', html)
        self.assertContains(self.post_item(base=''), 'Choose the manual entry that matches this type.')


class ShopTests(TallerTestCase):
    def setUp(self):
        super().setUp()
        self.village = Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa')
        self.shop = Shop.objects.create(slug='herreria', name='Herrería', place=self.village)
        self.rope = Item.objects.get(slug='cuerda')  # vale 1 mp
        self.sword = Item.objects.get(slug='espada_larga')

    def panel(self, response):
        html = response.content.decode()
        return html[html.index('id="articulos"'):html.index('id="titulo-en-partida"')]

    def test_crear_una_tienda_en_un_lugar(self):
        form = self.client.get(reverse('taller:shop_create') + '?lugar=villa').content.decode()
        self.assertIn(f'<option value="{self.village.pk}" selected>', form)
        response = self.client.post(reverse('taller:shop_create'), {
            'name': 'Almacén de Berta', 'place': self.village.pk, 'buys': 'on'})
        shop = Shop.objects.get(name='Almacén de Berta')
        self.assertRedirects(response, reverse('taller:shop_edit', args=['almacen_de_berta']))
        self.assertTrue(shop.buys)
        # La ficha del lugar la enseña, con un atajo para crear otra allí.
        place = self.client.get(reverse('taller:place_edit', args=['villa'])).content.decode()
        self.assertIn('>Almacén de Berta</a>', place)
        self.assertIn(f'{reverse("taller:shop_create")}?lugar=villa', place)

    def test_una_tienda_no_va_en_una_region(self):
        north = Place.objects.create(slug='norte', kind=Place.Kind.KINGDOM, name='Norte')
        response = self.client.post(reverse('taller:shop_create'), {'name': 'X', 'place': north.pk})
        self.assertContains(response, 'Esa opción no está entre las disponibles')
        self.assertFalse(Shop.objects.filter(name='X').exists())

    def test_poner_a_la_venta_cambiar_y_quitar(self):
        url = reverse('taller:article_create', args=['herreria'])
        response = self.client.post(url, {'item': self.sword.pk, 'price_mo': '', 'price_mp': '', 'price_mc': '',
                                          'stock': '2'})
        self.assertRedirects(response, reverse('taller:shop_edit', args=['herreria']) + '#articulos',
                             fetch_redirect_response=False)
        row = ShopItem.objects.get(shop=self.shop, item=self.sword)
        self.assertEqual((row.price, row.stock), (None, 2))
        panel = self.panel(self.client.get(response['Location']))
        self.assertIn('A la venta: Espada larga.', panel)  # el aviso, en su panel
        self.assertIn('(su valor)', panel)
        self.assertIn('2 por partida', panel)
        self.assertIn('Lo compra por', panel)  # compra: paga la mitad del valor

        edit = reverse('taller:article_edit', args=[row.pk])
        cheap = self.client.post(edit, {'price_mo': '', 'price_mp': '', 'price_mc': '1', 'stock': ''})
        self.assertContains(cheap, 'Como mínimo')  # por menos, comprar y vender daría dinero
        self.assertRegex(cheap.content.decode(), r'<details class="taller-edit" open>')
        self.client.post(edit, {'price_mo': '20', 'price_mp': '', 'price_mc': '', 'stock': ''})
        row.refresh_from_db()
        self.assertEqual((row.price, row.stock), (2000, None))

        gone = self.client.post(reverse('taller:article_delete', args=[row.pk]), follow=True)
        self.assertIn('Ya no se vende: Espada larga.', self.panel(gone))
        self.assertFalse(ShopItem.objects.exists())

    def test_no_ofrece_lo_que_ya_vende(self):
        ShopItem.objects.create(shop=self.shop, item=self.rope)
        html = self.client.get(reverse('taller:shop_edit', args=['herreria'])).content.decode()
        select = html[html.index('name="item"'):html.index('</select>', html.index('name="item"'))]
        self.assertNotIn(f'<option value="{self.rope.pk}"', select)
        self.assertIn(f'<option value="{self.sword.pk}"', select)
        self.assertIn('<optgroup label="Arma">', select)  # agrupado por tipo

    def test_borrar_la_tienda_se_lleva_lo_que_vende(self):
        ShopItem.objects.create(shop=self.shop, item=self.rope)
        response = self.client.post(reverse('taller:shop_delete', args=['herreria']))
        self.assertRedirects(response, reverse('taller:shop_list'))
        self.assertFalse(Shop.objects.exists())
        self.assertFalse(ShopItem.objects.exists())
        self.assertTrue(Item.objects.filter(slug='cuerda').exists())  # el objeto sigue en el catálogo

    def test_las_tiendas_vacias_salen_en_lo_pendiente(self):
        html = self.client.get(reverse('taller:home')).content.decode()
        self.assertRegex(html, r'(?s)id="revisar-shop_empty".*?Herrería')
        self.assertIn(f'href="{reverse("taller:shop_edit", args=["herreria"])}#articulos"', html)
        self.assertRegex(self.client.get(reverse('taller:shop_list')).content.decode(), r'(?s)Herrería.*?Vacía')

    def test_cada_cosa_pide_su_permiso(self):
        self.client.force_login(author('sin_articulos', perms=('view_shop', 'change_shop')))
        page = self.client.get(reverse('taller:shop_edit', args=['herreria'])).content.decode()
        self.assertNotIn('Poner a la venta', page)
        self.assertNotIn('Borrar la tienda', page)
        response = self.client.post(reverse('taller:article_create', args=['herreria']), {'item': self.rope.pk})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.client.post(reverse('taller:shop_delete', args=['herreria'])).status_code, 404)
        self.assertTrue(Shop.objects.exists())

    def test_en_ingles(self):
        self.user.language = 'en'
        self.user.save()
        ShopItem.objects.create(shop=self.shop, item=self.sword, price=2000)
        html = self.client.get(reverse('taller:shop_edit', args=['herreria'])).content.decode()
        self.assertIn('For sale', html)
        self.assertIn('20 gp', html)


class SafetyTests(TallerTestCase):
    """Auditoría del 10-dic: lo que el taller no debe dejar hacer porque rompería una partida en curso
    o acabaría en un error 500."""

    def setUp(self):
        super().setUp()
        self.village = Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa',
                                            map=stored_image('Mapa de la villa'))
        self.inn = Place.objects.create(slug='posada', kind=Place.Kind.STRUCTURE, name='Posada', parent=self.village,
                                        area_x=0.1, area_y=0.1, area_w=0.2, area_h=0.2)

    def post_place(self, place, follow=False, **data):
        payload = {'name': place.name, 'kind': place.kind, 'parent': place.parent_id or '',
                   'entry_minutes': place.entry_minutes, 'order': 0,
                   'zone_parent': place.parent.slug if place.parent else '', **data}
        if place.map_id and 'map' not in data:
            payload['map'] = place.map_id
        for name in ('area_x', 'area_y', 'area_w', 'area_h'):
            payload.setdefault(name, '' if getattr(place, name) is None else getattr(place, name))
        return self.client.post(reverse('taller:place_edit', args=[place.slug]), payload, follow=follow)

    def game_in(self, place):
        campaign = make_game(self.user)
        campaign.place = place
        campaign.save()
        return campaign

    def test_una_zona_a_medias_no_rompe_la_pagina(self):
        response = self.post_place(self.inn, name='Otro nombre', area_x='')
        self.assertContains(response, 'La zona necesita las cuatro medidas')
        # La ficha se dibuja con lo guardado: el título y la vista previa no se rompen con lo rechazado.
        self.assertContains(response, '<h1>Posada</h1>', html=True)

    def test_no_pasa_a_region_si_algo_lo_usa(self):
        Shop.objects.create(slug='tienda', name='Tienda', place=self.village)
        forest = Place.objects.create(slug='bosque', kind=Place.Kind.WILDERNESS, name='Bosque')
        Route.objects.create(origin=self.village, destination=forest, minutes=30)
        self.game_in(self.village)
        response = self.post_place(self.village, kind='region')
        self.assertContains(response, 'No puede pasar a región ni a reino: tiene tiendas, tiene caminos, '
                                      'hay partidas en él')
        self.village.refresh_from_db()
        self.assertEqual(self.village.kind, Place.Kind.SETTLEMENT)

    def test_un_reino_con_regiones_dentro_sigue_siendo_contenedor(self):
        north = Place.objects.create(slug='norte', kind=Place.Kind.KINGDOM, name='Norte')
        Place.objects.create(slug='marca', kind=Place.Kind.REGION, name='Marca', parent=north)
        response = self.post_place(north, kind='settlement')
        self.assertContains(response, 'Dentro tiene regiones o reinos')

    def test_no_deja_sin_salida_un_lugar_con_partidas(self):
        self.game_in(self.inn)
        response = self.post_place(self.inn, parent='')
        self.assertContains(response, 'Así, Posada se quedaría sin ninguna salida y hay partidas allí')
        self.inn.refresh_from_db()
        self.assertEqual(self.inn.parent, self.village)

    def test_sin_partidas_se_deja_pero_avisa(self):
        response = self.post_place(self.village, kind='region', follow=True)
        self.assertContains(response, 'Posada se ha quedado sin salida')
        self.village.refresh_from_db()
        self.assertEqual(self.village.kind, Place.Kind.REGION)

    def test_quitar_el_mapa_avisa_de_las_zonas_de_dentro(self):
        response = self.post_place(self.village, map='', follow=True)
        self.assertContains(response, 'Sin mapa propio, lo que hay dentro (Posada) ya no se ve en ningún mapa')
        home = self.client.get(reverse('taller:home')).content.decode()
        self.assertRegex(home, r'(?s)id="revisar-zone_lost".*?Posada')

    def test_claves_en_minusculas_y_sin_las_palabras_de_las_direcciones(self):
        create = reverse('taller:place_create')
        base = {'kind': 'wilderness', 'parent': '', 'entry_minutes': 5, 'order': 0}
        self.client.post(create, {**base, 'name': 'Nuevo'})
        self.assertEqual(Place.objects.get(name='Nuevo').slug, 'nuevo_2')
        self.assertContains(self.client.post(create, {**base, 'name': 'Otro', 'slug': 'nuevo'}),
                            '«nuevo» no se puede usar como clave')
        self.client.post(create, {**base, 'name': 'Fuerte', 'slug': 'Fuerte'})
        self.assertEqual(Place.objects.get(name='Fuerte').slug, 'fuerte')
        self.assertContains(self.client.post(create, {**base, 'name': 'Fortín', 'slug': 'FUERTE'}),
                            'Ya hay un lugar con esa clave.')
        self.client.post(reverse('taller:shop_create'), {'name': 'Nueva', 'place': self.village.pk})
        self.assertEqual(Shop.objects.get(name='Nueva').slug, 'nueva_2')

    def test_un_choque_al_guardar_se_dice_en_el_formulario(self):
        shop = Shop.objects.create(slug='tienda', name='Tienda', place=self.village)
        with mock.patch('taller.forms.ShopItemForm.save', side_effect=IntegrityError):
            response = self.client.post(reverse('taller:article_create', args=[shop.slug]),
                                        {'item': Item.objects.get(slug='cuerda').pk})
        self.assertContains(response, 'Alguien acaba de guardar algo que choca con esto')

    def test_las_acciones_de_un_panel_piden_poder_cambiar_la_ficha(self):
        self.client.force_login(author('caminera', perms=('view_place', 'add_route')))
        forest = Place.objects.create(slug='bosque', kind=Place.Kind.WILDERNESS, name='Bosque')
        response = self.client.post(reverse('taller:route_create', args=[forest.slug]), {'minutes': 'x'})
        self.assertEqual(response.status_code, 404)

    def test_lo_pendiente_solo_de_lo_que_se_puede_ver(self):
        Place.objects.create(slug='faro', kind=Place.Kind.WILDERNESS, name='Faro')
        self.client.force_login(author('ilustradora', perms=('view_asset', 'change_asset')))
        self.assertNotContains(self.client.get(reverse('taller:home')), 'Faro')


class RepeatedNameTests(TallerTestCase):
    """Dos con el mismo nombre en el mismo sitio no se distinguen en la partida: no se dejan crear
    (sin mayúsculas, tildes ni espacios de más), y los que ya hubiera salen en lo pendiente."""

    def setUp(self):
        super().setUp()
        self.village = Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa')
        Place.objects.create(slug='posada', kind=Place.Kind.STRUCTURE, name='Posada', parent=self.village)

    def test_lugares_en_el_mismo_sitio(self):
        create = reverse('taller:place_create')
        base = {'kind': 'structure', 'parent': self.village.pk, 'entry_minutes': 2, 'order': 0}
        response = self.client.post(create, {**base, 'name': '  POSÁDA '})
        self.assertContains(response, 'Ya hay un lugar llamado «Posada» en el mismo sitio')
        # Fuera de la villa, otra «Posada» sí: se distinguen por dónde están.
        self.client.post(create, {**base, 'parent': '', 'name': 'Posada', 'kind': 'wilderness'})
        self.assertEqual(Place.objects.filter(name='Posada').count(), 2)

    def test_objetos_del_catalogo_en_los_dos_idiomas(self):
        create = reverse('taller:item_create')
        base = {'kind': 'weapon', 'base': 'espada_larga', 'value_mo': '15'}
        self.assertContains(self.client.post(create, {**base, 'name': 'espada LARGA'}),
                            'Ya hay un objeto llamado «Espada larga»')
        self.assertContains(self.client.post(create, {**base, 'name': 'Hoja fina', 'name_en': 'longsword'}),
                            'Ya hay un objeto llamado «Longsword»')
        self.assertFalse(Item.objects.filter(name__in=['espada LARGA', 'Hoja fina']).exists())

    def test_tiendas_del_mismo_lugar_e_imagenes_del_mismo_tipo(self):
        Shop.objects.create(slug='herreria', name='Herrería', place=self.village)
        response = self.client.post(reverse('taller:shop_create'), {'name': 'herreria', 'place': self.village.pk})
        self.assertContains(response, 'Ya hay una tienda llamada «Herrería» en este lugar')
        stored_image('Mapa del norte')
        response = self.client.post(reverse('taller:asset_create'), {
            'title': 'Mapa del Norte', 'kind': 'map', 'file': upload()})
        self.assertContains(response, 'Ya hay una imagen de este tipo llamada «Mapa del norte»')

    def test_los_que_ya_estaban_repetidos_salen_en_lo_pendiente(self):
        Place.objects.create(slug='posada_2', kind=Place.Kind.STRUCTURE, name='posada', parent=self.village)
        html = self.client.get(reverse('taller:home')).content.decode()
        self.assertRegex(html, r'(?s)id="revisar-repeated".*?posada')

    def test_sin_valor_no_se_culpa_a_la_mecanica(self):
        response = self.client.post(reverse('taller:item_create'), {'name': 'Hoja nueva', 'kind': 'weapon',
                                                                     'base': 'daga'})
        self.assertContains(response, 'Este campo es obligatorio.')
        self.assertNotContains(response, 'Elige la entrada del manual')

    def test_la_mecanica_lleva_su_tipo_para_filtrarla(self):
        form = self.client.get(reverse('taller:item_create')).content.decode()
        self.assertIn('data-mechanics', form)
        self.assertRegex(form, r'<option value="espada_larga" data-kind="weapon"')
        self.assertRegex(form, r'<option value="malla" data-kind="armor"')


def game_in(user, place):
    """Una partida con el héroe en `place`."""
    campaign = make_game(user)
    campaign.place = place
    campaign.save()
    return campaign


class PlaceDeleteTests(TallerTestCase):
    """Borrar un lugar: se van con él sus caminos; lo demás (lugares dentro, partidas, tiendas, un
    escenario que empieza en él) hay que quitarlo antes. Nunca deja atrapada una partida."""

    def setUp(self):
        super().setUp()
        self.village = Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa')
        self.inn = Place.objects.create(slug='posada', kind=Place.Kind.STRUCTURE, name='Posada', parent=self.village)
        self.forest = Place.objects.create(slug='bosque', kind=Place.Kind.WILDERNESS, name='Bosque')
        self.cave = Place.objects.create(slug='cueva', kind=Place.Kind.WILDERNESS, name='Cueva')
        Route.objects.create(origin=self.village, destination=self.forest, minutes=30)
        Route.objects.create(origin=self.forest, destination=self.cave, minutes=20)

    def delete(self, place, follow=True):
        return self.client.post(reverse('taller:place_delete', args=[place.slug]), follow=follow)

    def test_se_va_con_sus_caminos_y_avisa_de_quien_se_queda_sin_salida(self):
        response = self.delete(self.forest)
        self.assertFalse(Place.objects.filter(slug='bosque').exists())
        self.assertEqual(Route.objects.count(), 0)
        self.assertContains(response, 'Lugar borrado: Bosque.')
        self.assertContains(response, 'Cueva se ha quedado sin salida')
        self.assertNotContains(response, 'Villa se ha quedado sin salida')  # aún puede entrar en la posada
        self.assertEqual(response.redirect_chain[-1][0], reverse('taller:place_list'))

    def test_vuelve_a_la_ficha_del_lugar_de_fuera(self):
        response = self.delete(self.inn, follow=False)
        self.assertRedirects(response, reverse('taller:place_edit', args=['villa']))

    def test_la_ficha_dice_lo_que_se_va_con_el(self):
        page = self.client.get(reverse('taller:place_edit', args=['bosque']))
        self.assertContains(page, 'Desaparece del mundo, con sus 2 caminos.')
        self.assertRegex(page.content.decode(), r'(?s)Se quedarán sin salida.*?<li>Cueva</li>')
        self.assertContains(page, f'action="{reverse("taller:place_delete", args=["bosque"])}"')

    def test_lo_que_lo_impide_se_dice_y_no_se_borra(self):
        Shop.objects.create(slug='tienda', name='Tienda', place=self.village)
        game_in(self.user, self.village)
        Scenario.objects.create(slug='inicio', name='Inicio', start=self.village)
        reasons = ('Tiene 1 lugar dentro', 'Hay 1 partida en él.', 'El escenario «Inicio» empieza en él',
                   'Tiene 1 tienda')
        page = self.client.get(reverse('taller:place_edit', args=['villa']))
        for reason in reasons:
            self.assertContains(page, reason)
        self.assertNotContains(page, f'action="{reverse("taller:place_delete", args=["villa"])}"')
        response = self.delete(self.village)
        for reason in reasons:
            self.assertContains(response, reason)
        self.assertTrue(Place.objects.filter(slug='villa').exists())

    def test_no_deja_sin_salida_un_lugar_con_partidas(self):
        game_in(self.user, self.cave)
        response = self.delete(self.forest)
        self.assertContains(response, 'Cueva se quedaría sin ninguna salida y hay partidas allí')
        self.assertTrue(Place.objects.filter(slug='bosque').exists())

    def test_si_alguien_lo_usa_justo_ahora_no_falla(self):
        game_in(self.user, self.inn)
        with mock.patch('world.models.Place.delete_blockers', return_value=[]):  # como si llegara tarde
            response = self.delete(self.inn)
        self.assertContains(response, 'Ahora mismo se usa: no se ha borrado.')
        self.assertTrue(Place.objects.filter(slug='posada').exists())

    def test_pide_permiso_y_solo_por_post(self):
        self.assertEqual(self.client.get(reverse('taller:place_delete', args=['bosque'])).status_code, 405)
        self.client.force_login(author('sin_borrar', perms=('view_place', 'change_place')))
        self.assertEqual(self.delete(self.forest).status_code, 404)
        self.assertNotContains(self.client.get(reverse('taller:place_edit', args=['bosque'])), 'Borrar el lugar')

    def test_el_admin_tampoco_lo_deja(self):
        Shop.objects.create(slug='tienda', name='Tienda', place=self.forest)
        self.client.force_login(User.objects.create_superuser('admin', 'admin@example.com', 'x'))
        page = self.client.get(reverse('admin:world_place_delete', args=[self.forest.pk]))
        self.assertContains(page, 'Bosque: Tiene 1 tienda')
        self.client.post(reverse('admin:world_place_delete', args=[self.forest.pk]), {'post': 'yes'})
        self.assertTrue(Place.objects.filter(slug='bosque').exists())


class ScenarioTests(TallerTestCase):
    """Escenarios: dónde empieza cada aventura. Las partidas guardan su clave."""

    def setUp(self):
        super().setUp()
        self.village = Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa')
        self.forest = Place.objects.create(slug='bosque', kind=Place.Kind.WILDERNESS, name='Bosque')
        Route.objects.create(origin=self.village, destination=self.forest, minutes=30)
        self.north = Place.objects.create(slug='norte', kind=Place.Kind.REGION, name='Norte')

    def test_crear_uno(self):
        response = self.client.post(reverse('taller:scenario_create'), {
            'name': 'La cripta', 'start': self.forest.pk, 'description': 'Algo se mueve bajo el bosque.'}, follow=True)
        scenario = Scenario.objects.get(name='La cripta')
        self.assertEqual((scenario.slug, scenario.start), ('la_cripta', self.forest))
        self.assertContains(response, 'Guardado: La cripta.')
        self.assertNotContains(response, 'name="slug"')  # la clave ya no se cambia

    def test_solo_empieza_en_un_lugar_concreto(self):
        self.assertNotContains(self.client.get(reverse('taller:scenario_create')), f'value="{self.north.pk}"')
        response = self.client.post(reverse('taller:scenario_create'), {'name': 'Reino', 'start': self.north.pk})
        self.assertContains(response, 'Esa opción no está entre las disponibles')
        self.assertFalse(Scenario.objects.exists())

    def test_la_ficha_dice_como_empieza_la_partida(self):
        Scenario.objects.create(slug='cripta', name='Cripta', start=self.village)
        page = self.client.get(reverse('taller:scenario_edit', args=['cripta']))
        self.assertContains(page, 'El héroe aparece en Villa.')
        self.assertRegex(page.content.decode(), r'(?s)Desde allí puede ir a:.*?Bosque')
        islet = Place.objects.create(slug='islote', kind=Place.Kind.WILDERNESS, name='Islote')
        Scenario.objects.create(slug='naufragio', name='Naufragio', start=islet)
        self.assertContains(self.client.get(reverse('taller:scenario_edit', args=['naufragio'])),
                            'Sin salida: quien empiece aquí no podrá ir a ningún sitio')
        self.assertRegex(self.client.get(reverse('taller:scenario_list')).content.decode(),
                         r'(?s)Naufragio.*?Sin salida')

    def test_no_se_borra_el_de_las_partidas_nuevas_ni_uno_con_partidas(self):
        Scenario.objects.create(slug='villa_del_roble', name='Villa del Roble', start=self.village)
        make_game(self.user)  # las partidas nuevas son de «villa_del_roble»
        page = self.client.get(reverse('taller:scenario_edit', args=['villa_del_roble']))
        self.assertContains(page, 'Las partidas nuevas empiezan en este escenario.')
        self.assertContains(page, '1 partida es de este escenario.')
        self.assertContains(page, 'Las partidas nuevas empiezan en él. Hay 1 partida de este escenario.')
        response = self.client.post(reverse('taller:scenario_delete', args=['villa_del_roble']), follow=True)
        self.assertContains(response, 'Las partidas nuevas empiezan en él.')
        self.assertTrue(Scenario.objects.filter(slug='villa_del_roble').exists())

    def test_borrar_uno_sin_partidas_no_toca_su_lugar(self):
        Scenario.objects.create(slug='cripta', name='Cripta', start=self.forest)
        response = self.client.post(reverse('taller:scenario_delete', args=['cripta']), follow=True)
        self.assertContains(response, 'Escenario borrado: Cripta.')
        self.assertFalse(Scenario.objects.exists())
        self.assertTrue(Place.objects.filter(slug='bosque').exists())

    def test_si_falta_el_de_las_partidas_nuevas_se_dice_y_se_crea_con_su_clave(self):
        home = self.client.get(reverse('taller:home')).content.decode()
        self.assertRegex(home, r'(?s)id="revisar-start".*?«villa_del_roble»')
        listing = self.client.get(reverse('taller:scenario_list'))
        self.assertContains(listing, 'no existe')
        self.assertContains(listing, '?clave=villa_del_roble')
        form = self.client.get(reverse('taller:scenario_create') + '?clave=villa_del_roble')
        self.assertContains(form, 'value="villa_del_roble"')
        self.assertNotContains(self.client.get(reverse('taller:scenario_create') + '?clave=otra'), 'value="otra"')
        Scenario.objects.create(slug='villa_del_roble', name='Villa del Roble', start=self.village)
        self.assertNotContains(self.client.get(reverse('taller:home')), 'id="revisar-start"')

    def test_nombres_repetidos_y_claves_reservadas(self):
        Scenario.objects.create(slug='cripta', name='Cripta', start=self.forest)
        create = reverse('taller:scenario_create')
        self.assertContains(self.client.post(create, {'name': 'CRIPTA', 'start': self.village.pk}),
                            'Ya hay un escenario llamado «Cripta»')
        self.assertContains(self.client.post(create, {'name': 'Otra', 'slug': 'nuevo', 'start': self.village.pk}),
                            '«nuevo» no se puede usar como clave')

    def test_en_el_admin_la_clave_no_cambia_si_la_buscan_partidas(self):
        used = Scenario.objects.create(slug='villa_del_roble', name='Villa del Roble', start=self.village)
        used.slug = 'otra'
        with self.assertRaisesMessage(ValidationError, 'Las partidas lo buscan por su clave'):
            used.full_clean()
        free = Scenario.objects.create(slug='cripta', name='Cripta', start=self.forest)
        free.slug = 'la_cripta'
        free.full_clean()  # nadie la busca: se puede cambiar

    def test_permisos(self):
        self.client.force_login(author('lugares', perms=('view_place', 'change_place')))
        self.assertEqual(self.client.get(reverse('taller:scenario_list')).status_code, 404)
        self.assertNotContains(self.client.get(reverse('taller:home')), reverse('taller:scenario_list') + '"')
        self.client.force_login(author('lectora', perms=('view_scenario',)))
        self.assertEqual(self.client.get(reverse('taller:scenario_list')).status_code, 200)
        Scenario.objects.create(slug='cripta', name='Cripta', start=self.forest)
        self.assertEqual(self.client.get(reverse('taller:scenario_edit', args=['cripta'])).status_code, 404)
