"""Idiomas: perfil, selector, navegador, catálogo de traducciones y partidas en inglés.

El resto de la batería corre en español (LANGUAGE_FALLBACK='es' en pruebas); aquí se prueba
la regla real (main/language.py): perfil > cookie del selector > navegador > inglés.
"""
import importlib.util
import tempfile
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from game.models import Campaign, Turn
from game.services import spawn_foe, submit_turn
from game.test_turns import make_game

User = get_user_model()
ENGLISH = {'accept-language': 'en-GB,en;q=0.9'}


def i18n_tool():
    spec = importlib.util.spec_from_file_location('i18n_tool', Path(settings.BASE_DIR) / 'tools' / 'i18n.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@override_settings(LANGUAGE_FALLBACK='en')
class BrowserLanguageTests(TestCase):
    def landing(self, accept=None):
        headers = {'accept-language': accept} if accept is not None else {}
        return self.client.get(reverse('main:landing'), headers=headers)

    def assertSpanish(self, response):
        self.assertContains(response, '<html lang="es">')
        self.assertContains(response, 'Crónicas de Eldoria')

    def assertEnglish(self, response):
        self.assertContains(response, '<html lang="en">')
        self.assertContains(response, 'Chronicles of Eldoria')
        self.assertNotContains(response, 'Crónicas de Eldoria')

    def test_navegador_en_espanol(self):
        self.assertSpanish(self.landing('es-ES,es;q=0.9,en;q=0.8'))
        self.assertSpanish(self.landing('es-MX'))

    def test_navegador_en_ingles(self):
        self.assertEnglish(self.landing('en-US,en;q=0.9'))

    def test_otro_idioma_o_sin_cabecera_va_en_ingles(self):
        self.assertEnglish(self.landing('fr-FR,fr;q=0.9'))
        self.assertEnglish(self.landing())

    def test_basta_con_que_el_navegador_acepte_espanol(self):
        self.assertSpanish(self.landing('fr-FR, es;q=0.8'))

    def test_la_cookie_de_idioma_manda_sobre_el_navegador(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = 'en'
        self.assertEnglish(self.landing('es-ES'))

    def test_la_respuesta_declara_su_idioma(self):
        response = self.landing('en')
        self.assertIn('Accept-Language', response['Vary'])
        self.assertEqual(response['Content-Language'], 'en')

    def test_el_idioma_del_perfil_manda_sobre_cookie_y_navegador(self):
        user = User.objects.create_user('a', 'a@example.com', 'x', language='en')
        self.client.force_login(user)
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = 'es'
        self.assertEnglish(self.landing('es-ES'))
        user.language = 'es'
        user.save()
        self.assertSpanish(self.landing('en-US'))


@override_settings(LANGUAGE_FALLBACK='en')
class LanguageSwitchTests(TestCase):
    url = reverse('main:set_language')

    def test_sin_sesion_guarda_la_cookie_y_vuelve_a_la_pagina(self):
        response = self.client.post(self.url, {'language': 'es', 'next': '/partidas/'}, headers=ENGLISH)
        self.assertRedirects(response, '/partidas/', fetch_redirect_response=False)
        self.assertEqual(response.cookies[settings.LANGUAGE_COOKIE_NAME].value, 'es')
        self.assertContains(self.client.get(reverse('main:landing'), headers=ENGLISH), '<html lang="es">')

    def test_con_sesion_tambien_cambia_el_perfil(self):
        user = User.objects.create_user('a', 'a@example.com', 'x', language='es')
        self.client.force_login(user)
        self.client.post(self.url, {'language': 'en', 'next': '/'})
        user.refresh_from_db()
        self.assertEqual(user.language, 'en')

    def test_idioma_no_soportado_no_cambia_nada(self):
        response = self.client.post(self.url, {'language': 'fr', 'next': '/'})
        self.assertNotIn(settings.LANGUAGE_COOKIE_NAME, response.cookies)

    def test_no_redirige_fuera_del_sitio(self):
        response = self.client.post(self.url, {'language': 'en', 'next': 'https://malicioso.example/'})
        self.assertRedirects(response, '/', fetch_redirect_response=False)

    def test_solo_por_post(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_la_cabecera_muestra_el_selector(self):
        response = self.client.get(reverse('main:landing'), headers=ENGLISH)
        self.assertContains(response, 'name="language" value="es"')
        self.assertContains(response, 'value="en" lang="en" title="English"\n          aria-pressed="true"')

    def test_el_registro_guarda_el_idioma_con_el_que_se_ve_la_web(self):
        signup = {'email': 'h@example.com', 'username': 'heroe',
                  'password1': 'Clave-segura-8472', 'password2': 'Clave-segura-8472'}
        self.client.post(reverse('account_signup'), signup, headers=ENGLISH)
        self.assertEqual(User.objects.get(username='heroe').language, 'en')


class CatalogTests(SimpleTestCase):
    def test_todo_texto_tiene_traduccion_al_ingles(self):
        missing = [f'{one} ({refs[0]})' for (_ctx, one, _many), refs in i18n_tool().missing_translations()]
        self.assertEqual(missing, [], 'Ejecuta `python tools/i18n.py update`, traduce los msgstr vacíos y `compile`.')

    def test_el_mo_esta_compilado_con_el_po_actual(self):
        tool = i18n_tool()
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / 'django.mo'
            tool.write_mo(tool.read_po(), fresh)
            self.assertEqual(fresh.read_bytes(), tool.MO_PATH.read_bytes(), 'Ejecuta `python tools/i18n.py compile`.')

    def test_el_mo_espanol_esta_compilado_con_su_po(self):
        tool = i18n_tool()
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / 'django.mo'
            tool.write_mo(tool.read_po(tool.ES_PO_PATH), fresh, tool.ES_HEADER)
            self.assertEqual(fresh.read_bytes(), tool.ES_MO_PATH.read_bytes(),
                             'Ejecuta `python tools/i18n.py compile`.')

    def test_cada_sobrescritura_existe_en_django_o_allauth(self):
        # Si una actualización cambia un msgid, la sobrescritura deja de aplicarse sin avisar.
        self.assertEqual(i18n_tool().stale_overrides(), [])


class TuteoTests(TestCase):
    """U17: en español tratamos de «tú», también en los textos de allauth y Django."""

    USTED = ('Ha olvidado', 'regístrese', 'inicie sesión', 'Introduzca', 'usted', 'Usted', ' su ', 'Su ',
             'Asegúrese', 'Le hemos', 'Inténtelo', 'tiene una cuenta')

    def assert_tuteo(self, response, *expected):
        for text in expected:
            self.assertContains(response, text)
        for text in self.USTED:
            self.assertNotContains(response, text)

    def test_entrar(self):
        self.assert_tuteo(self.client.get(reverse('account_login')), '¿Has olvidado tu contraseña?', 'regístrate')

    def test_registro_y_sus_errores(self):
        self.assert_tuteo(self.client.get(reverse('account_signup')), '¿Ya tienes cuenta?', 'inicia sesión')
        response = self.client.post(reverse('account_signup'), {
            'email': 'no-es-un-correo', 'username': 'heroe', 'password1': '12345678', 'password2': '1234',
        })
        self.assert_tuteo(response, 'Introduce una dirección de correo electrónico válida.')

    def test_recuperar_la_contrasena(self):
        self.assert_tuteo(self.client.get(reverse('account_reset_password')), 'Escribe tu correo electrónico')
        done = self.client.post(reverse('account_reset_password'), {'email': 'nadie@example.com'}, follow=True)
        self.assert_tuteo(done, 'Te hemos enviado un correo.')

    def test_salir(self):
        self.client.force_login(User.objects.create_user('a', 'a@example.com', 'x'))
        self.assert_tuteo(self.client.get(reverse('account_logout')), '¿Seguro que quieres cerrar sesión?')

    def test_las_contrasenas_debiles_se_explican_de_tu(self):
        from django.contrib.auth.password_validation import password_validators_help_texts
        texts = ' '.join(str(t) for t in password_validators_help_texts())
        self.assertIn('Tu contraseña no puede ser solo números.', texts)
        self.assertNotIn('Su contraseña', texts)


@override_settings(LANGUAGE_FALLBACK='en')
class EnglishGameTests(TestCase):
    """La IA responde en el idioma del perfil, escriba el jugador en el que escriba."""

    def setUp(self):
        self.user = User.objects.create_user('a', 'a@example.com', 'x', language='en')
        self.client.force_login(self.user)

    def game_with_wolf(self):
        campaign = make_game(self.user)
        spawn_foe(campaign, 'lobo')
        return Campaign.objects.get(pk=campaign.pk)

    def play(self, campaign, text):
        campaign.refresh_from_db()
        return submit_turn(campaign, request_id=uuid.uuid4(), text=text, expected_revision=campaign.revision)

    def test_con_el_perfil_en_ingles_se_narra_en_ingles(self):
        data = {'title': 'The hunters', 'name': 'Thalion', 'race': 'enano', 'hero_class': 'guerrero'}
        self.client.post(reverse('game:campaign_create'), data)
        turn = self.play(Campaign.objects.get(), 'Hello there')
        self.assertEqual(turn.narration, 'Thalion thinks it over, and nothing changes the situation.')

    def test_escribir_en_espanol_con_el_juego_en_ingles_responde_en_ingles(self):
        turn = self.play(self.game_with_wolf(), 'Ataco al lobo (lobo_1)')
        self.assertEqual(turn.intent, {'action': 'attack', 'target_id': 'lobo_1'})
        self.assertIn('Aria attacks Wolf', turn.narration)
        self.assertNotIn('Lobo', turn.narration)

    def test_cambiar_el_idioma_del_perfil_cambia_la_ia_desde_el_siguiente_turno(self):
        campaign = self.game_with_wolf()
        spawn_foe(campaign, 'lobo')  # dos lobos: el primero podría morir en el primer turno
        first = self.play(campaign, 'I attack wolf 1 (lobo_1)')
        self.user.language = 'es'
        self.user.save()
        second = self.play(Campaign.objects.get(pk=campaign.pk), 'Ataco al lobo 2 (lobo_2)')
        self.assertIn('Aria attacks Wolf', first.narration)
        self.assertIn('Aria ataca a Lobo', second.narration)
        self.assertEqual(Turn.objects.get(pk=first.pk).narration, first.narration)  # lo ya narrado no se reescribe

    def test_los_rechazos_van_en_el_idioma_del_perfil(self):
        turn = self.play(self.game_with_wolf(), 'Descanso junto al fuego')
        self.assertEqual(turn.rejection_reason, 'You cannot rest with enemies nearby.')

    def test_la_pantalla_de_juego_en_ingles(self):
        campaign = self.game_with_wolf()
        response = self.client.get(reverse('game:campaign_detail', args=[campaign.pk]))
        for text in ('Oak Village', 'Attack wolf 1', 'In sight', 'Strength', 'Human warrior', 'Medium shield',
                     'Longsword', '"gm": "Game Master"', 'What do you do?'):
            self.assertContains(response, text)
        for text in ('Maestro de Juego', 'Villa del Roble', 'Fuerza', 'Atacar a'):
            self.assertNotContains(response, text)
