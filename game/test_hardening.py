"""Etapa 1 del roadmap: fallos del servicio de turnos, vistas y configuración (S1–S13, U5)."""
import logging
import uuid
from datetime import timedelta
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from engine.dice import FixedDice
from game import services
from game.forms import SkillPointsForm
from game.models import Campaign, Foe, Hero, Turn
from game.services import (
    BUSY_REASON,
    GM_UNAVAILABLE,
    INTERNAL_ERROR,
    INTERRUPTED_REASON,
    STALE_REASON,
    spawn_foe,
    submit_turn,
)
from game.test_turns import ScriptedGM, make_game
from main.test_deploy import settings_with
from narrator.base import GameMasterError, GameMasterUnavailable
from narrator.fake import FakeGameMaster

User = get_user_model()


class CountingGM(ScriptedGM):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.interpret_calls = 0

    def interpret(self, context, text):
        self.interpret_calls += 1
        return super().interpret(context, text)


class TurnHardeningTests(TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.campaign = make_game(self.user)

    def submit(self, text='ataco', *, gm=None, dice=None, revision=None):
        self.campaign.refresh_from_db()
        return submit_turn(
            self.campaign, request_id=uuid.uuid4(), text=text,
            expected_revision=self.campaign.revision if revision is None else revision,
            gm=gm or FakeGameMaster(), dice=dice or FixedDice([1, 1] * 5),
        )

    # ------------------------------------------------ S1: sin gastar el modelo
    def test_revision_obsoleta_se_rechaza_sin_llamar_al_modelo(self):
        gm = CountingGM({'action': 'converse'})
        turn = self.submit(gm=gm, revision=self.campaign.revision + 7)
        self.assertEqual((turn.status, turn.rejection_reason), (Turn.Status.REJECTED, str(STALE_REASON)))
        self.assertEqual(gm.interpret_calls, 0)

    def test_heroe_muerto_se_rechaza_sin_llamar_al_modelo(self):
        Hero.objects.filter(campaign=self.campaign).update(hp=-10)
        gm = CountingGM({'action': 'converse'})
        turn = self.submit(gm=gm)
        self.assertEqual(turn.status, Turn.Status.REJECTED)
        self.assertEqual(turn.rejection_reason, 'Aria ha muerto.')
        self.assertEqual(gm.interpret_calls, 0)

    def test_un_solo_turno_en_curso_por_partida(self):
        Turn.objects.create(campaign=self.campaign, request_id=uuid.uuid4(), player_text='x', revision_seen=0)
        gm = CountingGM({'action': 'converse'})
        turn = self.submit(gm=gm)
        self.assertEqual((turn.status, turn.rejection_reason), (Turn.Status.REJECTED, str(BUSY_REASON)))
        self.assertEqual(gm.interpret_calls, 0)

    # ------------------------------------------------ S2: nada se queda atascado
    def test_un_turno_atascado_caduca_y_no_bloquea_la_partida(self):
        stuck = Turn.objects.create(campaign=self.campaign, request_id=uuid.uuid4(), player_text='x', revision_seen=0)
        Turn.objects.filter(pk=stuck.pk).update(created_at=timezone.now() - timedelta(minutes=10))
        turn = self.submit('hola', gm=ScriptedGM({'action': 'converse'}))
        self.assertEqual(turn.status, Turn.Status.COMPLETE)
        stuck.refresh_from_db()
        self.assertEqual((stuck.status, stuck.rejection_reason), (Turn.Status.REJECTED, str(INTERRUPTED_REASON)))

    def test_abrir_la_partida_caduca_los_turnos_atascados(self):
        stuck = Turn.objects.create(campaign=self.campaign, request_id=uuid.uuid4(), player_text='x', revision_seen=0)
        Turn.objects.filter(pk=stuck.pk).update(created_at=timezone.now() - timedelta(minutes=10))
        self.client.force_login(self.user)
        self.client.get(reverse('game:campaign_detail', args=[self.campaign.pk]))
        stuck.refresh_from_db()
        self.assertEqual(stuck.status, Turn.Status.REJECTED)

    def test_un_error_interno_al_resolver_rechaza_el_turno_sin_efectos(self):
        spawn_foe(self.campaign, 'lobo')
        self.campaign.refresh_from_db()
        revision = self.campaign.revision
        with mock.patch.object(services, 'resolve_intent', side_effect=RuntimeError('fallo')):
            turn = self.submit('ataco al lobo', gm=ScriptedGM({'action': 'attack', 'target_id': 'lobo_1'}))
        self.assertEqual((turn.status, turn.rejection_reason), (Turn.Status.REJECTED, str(INTERNAL_ERROR)))
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.revision, revision)
        self.assertEqual(Hero.objects.get(campaign=self.campaign).hp, 20)

    # ------------------------------------------------ S5: no disponible ≠ no entendido
    def test_maestro_de_juego_caido_no_pide_reformular(self):
        turn = self.submit(gm=ScriptedGM(interpret_error=GameMasterUnavailable('sin red')))
        self.assertEqual((turn.status, turn.rejection_reason), (Turn.Status.REJECTED, str(GM_UNAVAILABLE)))

    def test_respuesta_inutilizable_si_pide_reformular(self):
        turn = self.submit(gm=ScriptedGM(interpret_error=GameMasterError('JSON roto')))
        self.assertEqual(turn.intent['action'], 'clarify')
        self.assertEqual(turn.status, Turn.Status.COMPLETE)

    # ------------------------------------------------ S3: héroe bloqueado y guardado parcial
    def test_un_turno_no_pisa_un_reparto_de_habilidades_simultaneo(self):
        spawn_foe(self.campaign, 'lobo')
        real = services.resolve_intent

        def meanwhile(*args, **kwargs):  # otro proceso reparte puntos mientras se resuelve
            Hero.objects.filter(campaign=self.campaign).update(skills={'sigilo': 3}, skill_points=0)
            return real(*args, **kwargs)

        with mock.patch.object(services, 'resolve_intent', side_effect=meanwhile):
            self.submit('ataco', gm=ScriptedGM({'action': 'attack', 'target_id': 'lobo_1'}))
        hero = Hero.objects.get(campaign=self.campaign)
        self.assertEqual((hero.skills, hero.skill_points), ({'sigilo': 3}, 0))

    # ------------------------------------------------ M1 en la base de datos
    def test_subir_de_nivel_guarda_el_nuevo_mana(self):
        Hero.objects.filter(campaign=self.campaign).update(hero_class='mago', mind=16, mp=10, max_mp=19, xp=9)
        spawn_foe(self.campaign, 'lobo')
        Foe.objects.filter(campaign=self.campaign).update(hp=1)
        # iniciativa: el héroe va primero
        self.submit('ataco', gm=ScriptedGM({'action': 'attack', 'target_id': 'lobo_1'}),
                    dice=FixedDice([10, 10, 1, 1, 10, 9, 3]))
        hero = Hero.objects.get(campaign=self.campaign)
        self.assertEqual((hero.level, hero.max_mp, hero.mp), (2, 22, 13))

    # ------------------------------------------------ S13
    def test_spawn_foe_usa_el_siguiente_numero_libre(self):
        spawn_foe(self.campaign, 'lobo')
        spawn_foe(self.campaign, 'lobo')
        Foe.objects.filter(campaign=self.campaign, ref='lobo_1').delete()
        self.assertEqual(spawn_foe(self.campaign, 'lobo').ref, 'lobo_3')


class RetryNarrationTests(TestCase):
    """S2, U5: botón «Reintentar narración»."""

    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.campaign = make_game(self.user)
        self.client.force_login(self.user)
        self.turn = submit_turn(self.campaign, request_id=uuid.uuid4(), text='hola', expected_revision=0,
                                gm=ScriptedGM({'action': 'converse'}, narrate_error=GameMasterUnavailable()))
        self.url = reverse('game:turn_narrate', args=[self.campaign.pk, self.turn.pk])

    def test_la_narracion_pendiente_ofrece_reintentar(self):
        self.assertEqual(self.turn.status, Turn.Status.PENDING_NARRATION)
        page = self.client.get(reverse('game:campaign_detail', args=[self.campaign.pk]))
        self.assertContains(page, 'Reintentar narración')
        self.assertContains(page, self.url)

    def test_reintentar_completa_el_turno(self):
        response = self.client.post(self.url)
        self.assertRedirects(response, reverse('game:campaign_detail', args=[self.campaign.pk]))
        self.turn.refresh_from_db()
        self.assertEqual(self.turn.status, Turn.Status.COMPLETE)
        self.assertTrue(self.turn.narration)

    def test_si_sigue_fallando_queda_pendiente_y_avisa(self):
        with mock.patch.object(services, 'get_game_master',
                               return_value=ScriptedGM(narrate_error=GameMasterUnavailable())):
            response = self.client.post(self.url, follow=True)
        self.turn.refresh_from_db()
        self.assertEqual(self.turn.status, Turn.Status.PENDING_NARRATION)
        self.assertContains(response, 'sigue sin poder narrar')

    def test_solo_por_post_y_solo_el_dueno(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        other = User.objects.create_user('b', 'b@example.com', 'x')
        self.client.force_login(other)
        self.assertEqual(self.client.post(self.url).status_code, 404)


class Error500Tests(TestCase):
    """S9, S10, S11: entradas raras que daban error 500."""

    def setUp(self):
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.campaign = make_game(self.user)
        self.client.force_login(self.user)

    def test_revision_fuera_de_rango(self):
        url = reverse('game:turn_submit', args=[self.campaign.pk])
        for revision in ('-1', str(10 ** 30)):
            with self.subTest(revision=revision):
                response = self.client.post(url, {'request_id': uuid.uuid4(), 'revision': revision, 'text': 'hola'},
                                            follow=True)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'Petición no válida')
        self.assertFalse(Turn.objects.exists())

    def test_doble_envio_de_habilidades(self):
        hero = Hero.objects.get(campaign=self.campaign)
        hero.skill_points = 4
        hero.save()
        first = SkillPointsForm({'buscar': 4}, hero=hero)
        second = SkillPointsForm({'buscar': 4}, hero=hero)  # leído antes de que el primero guarde
        self.assertTrue(first.is_valid() and second.is_valid())
        self.assertIsNotNone(first.save())
        self.assertIsNone(second.save())
        hero.refresh_from_db()
        self.assertEqual((hero.skills.get('buscar'), hero.skill_points), (4, 0))

    def test_doble_envio_de_habilidades_en_la_vista(self):
        Hero.objects.filter(campaign=self.campaign).update(skill_points=4)
        url = reverse('game:hero_skills', args=[self.campaign.pk])
        with mock.patch.object(SkillPointsForm, 'save', return_value=None):
            response = self.client.post(url, {'buscar': 4}, follow=True)
        self.assertContains(response, 'Esos puntos ya estaban repartidos.')

    def test_alta_de_usuarios_en_el_admin_pide_email(self):
        admin = User.objects.create_superuser('jefa', 'jefa@example.com', 'x')
        self.client.force_login(admin)
        url = reverse('admin:accounts_user_add')
        for name in ('uno', 'dos'):  # antes, el segundo chocaba con el email vacío del primero
            response = self.client.post(url, {
                'username': name, 'email': f'{name}@example.com', 'usable_password': 'true',
                'password1': 'Clave-segura-8472', 'password2': 'Clave-segura-8472',
            })
            self.assertEqual(response.status_code, 302, response.content[:300])
        self.assertEqual(User.objects.get(username='dos').email, 'dos@example.com')
        response = self.client.post(url, {'username': 'tres', 'usable_password': 'false'})
        self.assertEqual(response.status_code, 200)  # sin email: el formulario lo pide, no 500
        self.assertFalse(User.objects.filter(username='tres').exists())


class SettingsTests(TestCase):
    """S4, S6."""

    def test_sqlite_espera_en_vez_de_fallar_con_dos_escrituras(self):
        # Los settings reales sin DATABASE_URL, cargados en otro proceso: la batería puede estar
        # corriendo con PostgreSQL (TEST_DATABASE_URL), y lo que se comprueba es la rama de SQLite.
        options = settings_with({'DATABASE_URL': ''})['db']['OPTIONS']
        self.assertEqual(options['transaction_mode'], 'IMMEDIATE')
        self.assertGreaterEqual(options['timeout'], 10)

    def test_los_errores_se_registran_sin_depender_de_debug(self):
        self.assertIn('console', settings.LOGGING['root']['handlers'])
        self.assertIn('console', settings.LOGGING['loggers']['django']['handlers'])
        with self.assertLogs('game.services', level='ERROR'):
            user = User.objects.create_user('a', 'a@example.com', 'x')
            campaign = make_game(user)
            with mock.patch.object(services, 'resolve_intent', side_effect=RuntimeError('fallo')):
                submit_turn(campaign, request_id=uuid.uuid4(), text='hola', expected_revision=0,
                            gm=ScriptedGM({'action': 'converse'}))
        self.assertTrue(Campaign.objects.exists())
