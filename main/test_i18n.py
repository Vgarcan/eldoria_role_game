"""Idiomas: regla del navegador, catálogo de traducciones completo y partidas en inglés.

El resto de la batería corre en español (LANGUAGE_FALLBACK='es' en pruebas); aquí se prueba
la regla real: inglés salvo que el navegador acepte español.
"""
import importlib.util
import tempfile
import uuid
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from game.models import Campaign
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


@override_settings(LANGUAGE_FALLBACK='en')
class EnglishGameTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.client.force_login(self.user)

    def test_una_partida_creada_en_ingles_se_narra_en_ingles(self):
        data = {'title': 'The hunters', 'name': 'Thalion', 'race': 'enano', 'hero_class': 'guerrero'}
        self.client.post(reverse('game:campaign_create'), data, headers=ENGLISH)
        campaign = Campaign.objects.get()
        self.assertEqual(campaign.language, 'en')
        turn = submit_turn(campaign, request_id=uuid.uuid4(), text='Hello there', expected_revision=campaign.revision)
        self.assertEqual(turn.narration, 'Thalion thinks it over, and nothing changes the situation.')

    def test_una_partida_creada_en_espanol_sigue_en_espanol(self):
        data = {'title': 'Los cazadores', 'name': 'Thalion', 'race': 'enano', 'hero_class': 'guerrero'}
        self.client.post(reverse('game:campaign_create'), data, headers={'accept-language': 'es-ES'})
        self.assertEqual(Campaign.objects.get().language, 'es')

    def test_los_rechazos_van_en_el_idioma_de_la_partida(self):
        campaign = make_game(self.user)
        Campaign.objects.filter(pk=campaign.pk).update(language='en')
        campaign.refresh_from_db()
        spawn_foe(campaign, 'lobo')
        campaign.refresh_from_db()
        turn = submit_turn(campaign, request_id=uuid.uuid4(), text='I rest by the fire', expected_revision=campaign.revision)
        self.assertEqual(turn.rejection_reason, 'You cannot rest with enemies nearby.')

    def test_el_combate_se_narra_con_nombres_en_ingles(self):
        campaign = make_game(self.user)
        Campaign.objects.filter(pk=campaign.pk).update(language='en')
        campaign.refresh_from_db()
        spawn_foe(campaign, 'lobo')
        campaign.refresh_from_db()
        turn = submit_turn(campaign, request_id=uuid.uuid4(), text='I attack wolf 1 (lobo_1)', expected_revision=campaign.revision)
        self.assertEqual(turn.intent, {'action': 'attack', 'target_id': 'lobo_1'})
        self.assertIn('Aria attacks Wolf', turn.narration)
        self.assertNotIn('Lobo', turn.narration)

    def test_la_pantalla_de_juego_en_ingles(self):
        campaign = make_game(self.user)
        spawn_foe(campaign, 'lobo')
        response = self.client.get(reverse('game:campaign_detail', args=[campaign.pk]), headers=ENGLISH)
        for text in ('Oak Village', 'Attack wolf 1', 'In sight', 'Strength', 'Human warrior', 'Medium shield',
                     'Longsword', '"gm": "Game Master"', 'What do you do?'):
            self.assertContains(response, text)
        for text in ('Maestro de Juego', 'Villa del Roble', 'Fuerza', 'Atacar a'):
            self.assertNotContains(response, text)
