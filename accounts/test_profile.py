"""Perfil del jugador: KPI, ajustes de idioma y foto (validada y recodificada)."""
import shutil
import tempfile
import uuid
from io import BytesIO
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from PIL.JpegImagePlugin import JpegImageFile

from game.models import Turn
from game.test_turns import make_game

from .stats import player_stats

User = get_user_model()


def image_upload(fmt='JPEG', size=(600, 400), name='foto.jpg', description=''):
    buffer = BytesIO()
    image = Image.new('RGB', size, (120, 80, 40))
    kwargs = {}
    if description:  # metadato EXIF que no debe sobrevivir
        exif = Image.Exif()
        exif[0x010E] = description
        kwargs['exif'] = exif
    image.save(buffer, fmt, **kwargs)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f'image/{fmt.lower()}')


def add_turn(campaign, events, status=Turn.Status.COMPLETE):
    return Turn.objects.create(campaign=campaign, request_id=uuid.uuid4(), player_text='x',
                               status=status, revision_seen=0, events=events)


class PlayerStatsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('a', 'a@example.com', 'x')

    def test_sin_partidas_todo_a_cero(self):
        stats = player_stats(self.user)
        self.assertEqual(stats.adventures, 0)
        self.assertIsNone(stats.check_rate)
        self.assertIsNone(stats.hit_rate)

    def test_cuenta_las_hazanas_del_jugador(self):
        campaign = make_game(self.user)  # héroe Aria, guerrero
        add_turn(campaign, [{'type': 'skill_check', 'success': True}])
        add_turn(campaign, [{'type': 'skill_check', 'success': False}])
        add_turn(campaign, [
            {'type': 'attack', 'attacker': 'Aria', 'hit': True, 'critical': True},
            {'type': 'foe_defeated', 'target': 'Lobo'},
        ])
        add_turn(campaign, [
            {'type': 'attack', 'attacker': 'Aria', 'hit': False, 'critical': False},
            {'type': 'attack', 'attacker': 'Lobo', 'hit': True, 'critical': False},  # contraataque: no cuenta
            {'type': 'hero_down', 'target': 'Aria'},
        ])
        add_turn(campaign, [{'type': 'skill_check', 'success': True}], status=Turn.Status.REJECTED)
        make_game(self.user, name='Borin', hero_class='explorador', level=3, hp=-10)

        stats = player_stats(self.user)
        self.assertEqual((stats.adventures, stats.heroes_alive, stats.heroes_fallen), (2, 1, 1))
        self.assertEqual((stats.turns, stats.checks, stats.checks_passed, stats.check_rate), (4, 2, 1, 50))
        self.assertEqual((stats.attacks, stats.hits, stats.criticals, stats.hit_rate), (2, 1, 1, 50))
        self.assertEqual((stats.foes_defeated, stats.times_down, stats.best_level), (1, 1, 3))

    def test_no_mezcla_jugadores(self):
        other = User.objects.create_user('b', 'b@example.com', 'x')
        add_turn(make_game(other), [{'type': 'foe_defeated', 'target': 'Lobo'}])
        self.assertEqual(player_stats(self.user).foes_defeated, 0)


class ProfilePageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('heroe', 'h@example.com', 'x')
        self.client.force_login(self.user)

    def test_exige_sesion(self):
        self.client.logout()
        for name in ('accounts:profile', 'accounts:settings'):
            response = self.client.get(reverse(name))
            self.assertRedirects(response, f"{reverse('account_login')}?next={reverse(name)}",
                                 fetch_redirect_response=False)

    def test_perfil_vacio_invita_a_empezar(self):
        response = self.client.get(reverse('accounts:profile'))
        self.assertContains(response, 'Salón del aventurero')
        self.assertContains(response, 'Tus hazañas aparecerán aquí')

    def test_perfil_con_kpi_y_partidas_recientes(self):
        campaign = make_game(self.user)
        add_turn(campaign, [{'type': 'skill_check', 'success': True}])
        response = self.client.get(reverse('accounts:profile'))
        self.assertContains(response, 'Pruebas superadas')
        self.assertContains(response, '100<small>%</small>')
        self.assertContains(response, 'Guerrero')  # clase favorita
        self.assertContains(response, reverse('game:campaign_detail', args=[campaign.pk]))

    def test_la_cabecera_enlaza_al_perfil(self):
        self.assertContains(self.client.get(reverse('main:landing')), f'href="{reverse("accounts:profile")}"')


@override_settings(LANGUAGE_FALLBACK='es')
class ProfileSettingsTests(TestCase):
    url = reverse('accounts:settings')

    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)
        self.user = User.objects.create_user('heroe', 'h@example.com', 'x', language='es')
        self.client.force_login(self.user)

    def save(self, **data):
        data.setdefault('language', self.user.language)
        return self.client.post(self.url, data)

    def test_cambiar_idioma_cambia_perfil_cookie_y_aviso(self):
        response = self.save(language='en')
        self.assertRedirects(response, reverse('accounts:profile'), fetch_redirect_response=False)
        self.user.refresh_from_db()
        self.assertEqual(self.user.language, 'en')
        self.assertEqual(response.cookies[settings.LANGUAGE_COOKIE_NAME].value, 'en')
        page = self.client.get(reverse('accounts:profile'))
        self.assertContains(page, 'Settings saved.')
        self.assertContains(page, '<html lang="en">')

    def test_la_foto_se_recorta_recodifica_y_pierde_los_metadatos(self):
        self.save(avatar=image_upload(description='Casa de Aria, 40.4N 3.7W'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.avatar.name.startswith('avatars/'))
        self.assertTrue(self.user.avatar.name.endswith('.webp'))
        self.assertNotIn('foto', self.user.avatar.name)  # nombre original descartado
        data = Path(self.user.avatar.path).read_bytes()
        self.assertNotIn(b'Casa de Aria', data)
        with Image.open(self.user.avatar.path) as image:
            self.assertEqual((image.format, image.size), ('WEBP', (256, 256)))
            self.assertFalse(image.getexif())

    def test_cambiar_o_quitar_la_foto_borra_la_anterior(self):
        self.save(avatar=image_upload())
        self.user.refresh_from_db()
        first = Path(self.user.avatar.path)
        self.save(avatar=image_upload(fmt='PNG', name='otra.png'))
        self.user.refresh_from_db()
        second = Path(self.user.avatar.path)
        self.assertFalse(first.exists())
        self.assertTrue(second.exists())
        self.save(remove_avatar='on')
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)
        self.assertFalse(second.exists())

    def test_rechaza_lo_que_no_es_una_imagen(self):
        fake = SimpleUploadedFile('foto.png', b'<script>alert(1)</script>', content_type='image/png')
        response = self.save(avatar=fake)
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)

    def test_rechaza_formatos_no_admitidos(self):
        response = self.save(avatar=image_upload(fmt='BMP', name='foto.bmp'))
        self.assertContains(response, 'Usa una imagen JPG, PNG, WebP o GIF.')

    def test_rechaza_archivos_demasiado_grandes(self):
        with mock.patch('accounts.avatars.MAX_UPLOAD_BYTES', 100):
            response = self.save(avatar=image_upload())
        self.assertContains(response, 'La imagen es demasiado grande.')
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)

    def test_png_con_demasiados_pixeles_se_rechaza(self):
        """B3: PNG, WebP y GIF se descodifican enteros, así que su tope de píxeles es más bajo que el
        de JPG (que se descodifica ya reducido)."""
        with mock.patch('accounts.avatars.MAX_PIXELS_OTHER', 600 * 400 - 1):
            response = self.save(avatar=image_upload(fmt='PNG', name='foto.png'))
            self.assertContains(response, 'La imagen tiene demasiada resolución.')
            self.user.refresh_from_db()
            self.assertFalse(self.user.avatar)
            self.save(avatar=image_upload())  # la misma resolución en JPG, sí
        self.user.refresh_from_db()
        self.assertTrue(self.user.avatar)

    def test_el_jpg_se_descodifica_reducido_y_respeta_la_orientacion(self):
        buffer = BytesIO()
        image = Image.new('RGB', (600, 400), (200, 0, 0))
        image.paste((0, 0, 200), (300, 0, 600, 400))  # mitad izquierda roja, derecha azul
        exif = Image.Exif()
        exif[0x0112] = 6  # foto hecha con el móvil girado: se muestra girada 90° a la derecha
        image.save(buffer, 'JPEG', exif=exif)
        upload = SimpleUploadedFile('foto.jpg', buffer.getvalue(), content_type='image/jpeg')
        with mock.patch.object(JpegImageFile, 'draft', autospec=True, side_effect=JpegImageFile.draft) as draft:
            self.save(avatar=upload)
        draft.assert_called_once_with(mock.ANY, 'RGB', (256, 256))
        self.user.refresh_from_db()
        with Image.open(self.user.avatar.path) as avatar:
            rgb = avatar.convert('RGB')
            top, bottom = rgb.getpixel((128, 30)), rgb.getpixel((128, 225))
        self.assertGreater(top[0], top[2])  # arriba queda lo que estaba a la izquierda: rojo
        self.assertGreater(bottom[2], bottom[0])

    def test_la_foto_aparece_en_la_cabecera(self):
        self.save(avatar=image_upload())
        self.user.refresh_from_db()
        self.assertContains(self.client.get(reverse('main:landing')), f'src="{self.user.avatar.url}"')
