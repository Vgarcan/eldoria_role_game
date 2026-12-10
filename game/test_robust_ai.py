"""Etapa 6, IA robusta: plazas del modelo, límite de acciones, narración en segundo plano,
objetivo ambiguo, nombre del héroe y comprobaciones de configuración."""
import logging
import uuid
from datetime import timedelta

from django.core.checks import run_checks
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from engine.dice import FixedDice
from game.forms import NewCampaignForm
from game.limits import MAX_NARRATION_ATTEMPTS, model_slot
from game.models import Campaign, Foe, ModelSlot, Turn, narration_lease
from game.services import TurnError, _names_foe, narrate_turn, spawn_foe, submit_turn
from game.test_turns import ATTACK, HERO_FIRST, ScriptedGM, User, make_game
from narrator.base import GameMasterUnavailable
from narrator.fake import FakeGameMaster


class ModelGM(ScriptedGM):
    """Como ScriptedGM, pero se presenta como un Maestro de Juego que llama a un modelo."""

    calls_model = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.slots_held = []

    def interpret(self, context, text):
        self.slots_held.append(ModelSlot.objects.exclude(holder='').count())
        return super().interpret(context, text)


class ServiceTestCase(TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)  # los fallos simulados se registran a propósito
        self.addCleanup(logging.disable, logging.NOTSET)
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.campaign = make_game(self.user)

    def submit(self, text='hola', *, gm=None, dice=None, request_id=None, narrate=True, campaign=None):
        campaign = campaign or self.campaign
        campaign.refresh_from_db()
        return submit_turn(
            campaign, request_id=request_id or uuid.uuid4(), text=text, expected_revision=campaign.revision,
            gm=gm or FakeGameMaster(), dice=dice or FixedDice([1, 1] * 5), narrate=narrate,
        )

    def occupy_all_slots(self, until=None):
        until = until or timezone.now() + timedelta(minutes=5)
        ModelSlot.objects.update_or_create(pk=1, defaults={'holder': 'otro', 'until': until})


@override_settings(OLLAMA_MAX_CONCURRENT=1, OLLAMA_QUEUE_WAIT=0)
class ModelSlotTests(ServiceTestCase):
    """Tope de llamadas simultáneas al modelo, válido entre procesos."""

    def test_la_llamada_ocupa_una_plaza_y_la_devuelve(self):
        gm = ModelGM({'action': 'converse'})
        turn = self.submit(gm=gm)
        self.assertEqual(turn.status, Turn.Status.COMPLETE)
        self.assertEqual(gm.slots_held, [1])  # durante la llamada, ocupada
        self.assertFalse(ModelSlot.objects.exclude(holder='').exists())  # después, libre

    def test_sin_plaza_la_accion_se_rechaza_sin_efectos(self):
        self.occupy_all_slots()
        gm = ModelGM({'action': 'skill_check', 'skill': 'buscar'})
        turn = self.submit('busco huellas', gm=gm)
        self.assertEqual(turn.status, Turn.Status.REJECTED)
        self.assertIn('atendiendo otras partidas', turn.rejection_reason)
        self.assertEqual(gm.slots_held, [])  # no se llegó a llamar al modelo
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.revision, 0)

    def test_sin_plaza_para_narrar_el_resultado_queda_y_se_puede_reintentar(self):
        gm = ModelGM({'action': 'skill_check', 'skill': 'buscar'})
        turn = self.submit('busco huellas', gm=gm, narrate=False)
        self.occupy_all_slots()
        turn = narrate_turn(turn, gm)
        self.assertEqual(turn.status, Turn.Status.PENDING_NARRATION)
        self.assertEqual(turn.narration_attempts, 1)
        self.assertEqual(turn.narration_state, 'failed')
        self.assertEqual(gm.narrate_calls, 0)
        ModelSlot.objects.update(holder='', until=None)
        self.assertEqual(narrate_turn(turn, gm).status, Turn.Status.COMPLETE)

    def test_una_plaza_caducada_se_reutiliza(self):
        self.occupy_all_slots(until=timezone.now() - timedelta(seconds=1))  # su proceso murió
        turn = self.submit(gm=ModelGM({'action': 'converse'}))
        self.assertEqual(turn.status, Turn.Status.COMPLETE)

    def test_la_plaza_se_libera_aunque_el_modelo_falle(self):
        turn = self.submit(gm=ModelGM(interpret_error=GameMasterUnavailable('caído')))
        self.assertEqual(turn.status, Turn.Status.REJECTED)
        self.assertFalse(ModelSlot.objects.exclude(holder='').exists())

    def test_el_maestro_falso_no_reserva_plazas(self):
        self.occupy_all_slots()
        self.assertEqual(self.submit().status, Turn.Status.COMPLETE)

    @override_settings(OLLAMA_MAX_CONCURRENT=2)
    def test_varias_plazas_a_la_vez(self):
        gm = ModelGM()
        with model_slot(gm), model_slot(gm):
            self.assertEqual(ModelSlot.objects.exclude(holder='').count(), 2)
        self.assertEqual(ModelSlot.objects.exclude(holder='').count(), 0)


@override_settings(OLLAMA_MAX_CONCURRENT=2, OLLAMA_QUEUE_WAIT=0, OLLAMA_MAX_PER_PLAYER=1)
class FairUseTests(ServiceTestCase):
    """B7: un jugador no acapara el modelo, ni con varias partidas ni reintentando la narración."""

    def busy_elsewhere(self, player, until=None):
        """Una llamada del jugador en otra partida (o en otra pestaña) ocupa la plaza 1."""
        until = until or timezone.now() + timedelta(minutes=5)
        ModelSlot.objects.update_or_create(pk=1, defaults={'holder': 'otra', 'until': until, 'player': player})

    def test_con_su_llamada_anterior_en_curso_espera_y_se_le_explica(self):
        self.busy_elsewhere(self.user)
        gm = ModelGM({'action': 'converse'})
        turn = self.submit(gm=gm, campaign=make_game(self.user))
        self.assertEqual(turn.status, Turn.Status.REJECTED)
        self.assertIn('aún está con tu acción anterior', turn.rejection_reason)
        self.assertEqual(gm.slots_held, [])  # la plaza 2 seguía libre, pero no era para él

    def test_la_plaza_libre_es_para_los_demas(self):
        self.busy_elsewhere(self.user)
        stranger = make_game(User.objects.create_user('b', 'b@example.com', 'x'))
        gm = ModelGM({'action': 'converse'})
        self.assertEqual(self.submit(gm=gm, campaign=stranger).status, Turn.Status.COMPLETE)
        self.assertEqual(gm.slots_held, [2])

    def test_una_llamada_suya_caducada_no_cuenta(self):
        self.busy_elsewhere(self.user, until=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.submit(gm=ModelGM({'action': 'converse'})).status, Turn.Status.COMPLETE)

    @override_settings(OLLAMA_MAX_PER_PLAYER=0)
    def test_sin_tope_por_jugador(self):
        self.busy_elsewhere(self.user)
        self.assertEqual(self.submit(gm=ModelGM({'action': 'converse'})).status, Turn.Status.COMPLETE)

    def test_la_plaza_dice_de_quien_es_mientras_dura(self):
        with model_slot(ModelGM(), self.user.pk):
            self.assertNotEqual(ModelSlot.objects.get(player=self.user).holder, '')
        self.assertFalse(ModelSlot.objects.filter(player__isnull=False).exists())

    def test_la_narracion_no_se_reintenta_sin_fin(self):
        gm = ModelGM({'action': 'skill_check', 'skill': 'buscar'}, narrate_error=GameMasterUnavailable('caído'))
        turn = self.submit('busco huellas', gm=gm, narrate=False)
        for _ in range(MAX_NARRATION_ATTEMPTS):
            turn = narrate_turn(turn, gm)
            self.assertEqual(turn.status, Turn.Status.PENDING_NARRATION)
        turn = narrate_turn(turn, gm)  # el siguiente reintento da los hechos tal cual
        self.assertEqual(turn.status, Turn.Status.COMPLETE)
        self.assertIn('lo intenta', turn.narration)
        self.assertEqual(gm.narrate_calls, MAX_NARRATION_ATTEMPTS)  # sin volver a llamar al modelo

    @override_settings(GAME_CAMPAIGNS_PER_DAY=1)
    def test_partidas_nuevas_al_dia(self):
        form = NewCampaignForm({'title': 'Otra', 'name': 'Aria', 'race': 'enano', 'hero_class': 'guerrero'},
                               owner=self.user)
        self.assertFalse(form.is_valid())
        self.assertIn('Has creado 1 partida en las últimas 24 horas', str(form.non_field_errors()))
        Campaign.objects.update(created_at=timezone.now() - timedelta(hours=25))
        form = NewCampaignForm({'title': 'Otra', 'name': 'Aria', 'race': 'enano', 'hero_class': 'guerrero'},
                               owner=self.user)
        self.assertTrue(form.is_valid(), form.errors)


class TurnLimitTests(ServiceTestCase):
    """Límite de acciones por jugador (en todas sus partidas)."""

    @override_settings(GAME_TURNS_PER_MINUTE=2)
    def test_demasiadas_acciones_por_minuto(self):
        self.submit()
        self.submit()
        with self.assertRaisesMessage(TurnError, 'demasiado rápido'):
            self.submit()
        self.assertEqual(Turn.objects.count(), 2)  # el intento frenado no deja turno

    @override_settings(GAME_TURNS_PER_MINUTE=2)
    def test_pasado_el_minuto_se_puede_seguir(self):
        self.submit()
        self.submit()
        Turn.objects.update(created_at=timezone.now() - timedelta(seconds=61))
        self.assertEqual(self.submit().status, Turn.Status.COMPLETE)

    @override_settings(GAME_TURNS_PER_DAY=2)
    def test_limite_diario(self):
        self.submit()
        self.submit()
        Turn.objects.update(created_at=timezone.now() - timedelta(hours=2))
        with self.assertRaisesMessage(TurnError, 'límite de 2 acciones en 24 horas'):
            self.submit()
        Turn.objects.update(created_at=timezone.now() - timedelta(hours=25))
        self.assertEqual(self.submit().status, Turn.Status.COMPLETE)

    @override_settings(GAME_TURNS_PER_MINUTE=1)
    def test_reenviar_la_misma_peticion_no_cuenta(self):
        request_id = uuid.uuid4()
        first = self.submit(request_id=request_id)
        self.assertEqual(self.submit(request_id=request_id).pk, first.pk)

    @override_settings(GAME_TURNS_PER_MINUTE=2)
    def test_cuenta_todas_las_partidas_del_jugador_y_solo_las_suyas(self):
        other_campaign = make_game(self.user)
        self.submit()
        self.submit(campaign=other_campaign)
        with self.assertRaises(TurnError):
            self.submit()
        stranger = make_game(User.objects.create_user('b', 'b@example.com', 'x'))
        self.assertEqual(self.submit(campaign=stranger).status, Turn.Status.COMPLETE)

    @override_settings(GAME_TURNS_PER_MINUTE=1)
    def test_los_rechazos_tambien_cuentan(self):
        self.submit('x' * 2)  # se resuelve
        Turn.objects.update(status=Turn.Status.REJECTED)
        with self.assertRaises(TurnError):
            self.submit()


class BackgroundNarrationTests(ServiceTestCase):
    """La narración se pide aparte; una sola petición llama al modelo por turno."""

    def test_sin_narrar_el_turno_queda_resuelto_y_en_cola(self):
        gm = ScriptedGM({'action': 'skill_check', 'skill': 'buscar'})
        turn = self.submit('busco huellas', gm=gm, dice=FixedDice([5, 6]), narrate=False)
        self.assertEqual(turn.status, Turn.Status.PENDING_NARRATION)
        self.assertEqual(turn.narration_state, 'queued')
        self.assertEqual(turn.events[0]['type'], 'skill_check')  # el resultado ya está confirmado
        self.assertEqual(gm.narrate_calls, 0)
        turn = narrate_turn(turn, gm)
        self.assertEqual(turn.status, Turn.Status.COMPLETE)
        self.assertIn('2d10', turn.narration)

    def test_una_aclaracion_se_completa_al_momento(self):
        turn = self.submit('ataco', narrate=False)  # sin enemigos: pregunta
        self.assertEqual(turn.status, Turn.Status.COMPLETE)

    def test_si_otra_peticion_la_esta_narrando_no_se_llama_otra_vez(self):
        gm = ScriptedGM({'action': 'converse'})
        turn = self.submit(gm=gm, narrate=False)
        Turn.objects.filter(pk=turn.pk).update(narration_started_at=timezone.now())
        turn = narrate_turn(Turn.objects.get(pk=turn.pk), gm)
        self.assertEqual(gm.narrate_calls, 0)
        self.assertEqual(turn.narration_state, 'running')

    def test_una_reserva_caducada_se_vuelve_a_intentar(self):
        gm = ScriptedGM({'action': 'converse'})
        turn = self.submit(gm=gm, narrate=False)
        stale = timezone.now() - narration_lease() - timedelta(seconds=1)
        Turn.objects.filter(pk=turn.pk).update(narration_started_at=stale)
        turn = Turn.objects.get(pk=turn.pk)
        self.assertEqual(turn.narration_state, 'queued')
        self.assertEqual(narrate_turn(turn, gm).status, Turn.Status.COMPLETE)
        self.assertEqual(gm.narrate_calls, 1)

    def test_un_fallo_suma_un_intento_y_suelta_la_reserva(self):
        gm = ScriptedGM({'action': 'converse'}, narrate_error=TimeoutError('caído'))
        turn = narrate_turn(self.submit(gm=gm, narrate=False), gm)
        self.assertEqual(turn.narration_attempts, 1)
        self.assertIsNone(turn.narration_started_at)
        self.assertEqual(turn.narration_state, 'failed')
        turn = narrate_turn(turn, gm)
        self.assertEqual(turn.narration_attempts, 2)

    def test_si_otra_peticion_se_queda_la_reserva_no_se_pisa_su_resultado(self):
        turn = self.submit(narrate=False)

        class SlowGM(FakeGameMaster):
            def narrate(self, context):
                # Mientras este proceso espera al modelo, su reserva caduca y otro la coge.
                Turn.objects.filter(pk=turn.pk).update(narration_started_at=timezone.now() + timedelta(seconds=1))
                return 'narración tardía'

        turn = narrate_turn(turn, SlowGM())
        self.assertEqual(turn.status, Turn.Status.PENDING_NARRATION)
        self.assertNotEqual(turn.narration, 'narración tardía')


class AmbiguousTargetTests(ServiceTestCase):
    """Con varios enemigos iguales, el objetivo lo dice el jugador, no el modelo."""

    TWO_WOLVES = [10, 10, 1, 1, 1, 1] + [1, 1] * 3  # iniciativa (Aria primero) y todos fallan

    def setUp(self):
        super().setUp()
        spawn_foe(self.campaign, 'lobo')
        spawn_foe(self.campaign, 'lobo')

    def attack(self, text, target='lobo_1'):
        gm = ScriptedGM({'action': 'attack', 'target_id': target})
        return self.submit(text, gm=gm, dice=FixedDice(self.TWO_WOLVES))

    def test_sin_decir_cual_se_pregunta(self):
        turn = self.attack('ataco al lobo')
        self.assertEqual(turn.intent['action'], 'clarify')
        self.assertEqual(turn.narration, '¿A cuál atacas? Di su número, por ejemplo «lobo 1».')
        self.assertEqual(turn.events, [])
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.revision, 2)  # solo las dos apariciones: el turno no tuvo efectos

    def test_diciendo_cual_se_ataca(self):
        turn = self.attack('ataco al lobo 2', 'lobo_2')
        self.assertEqual(turn.intent, {'action': 'attack', 'target_id': 'lobo_2'})
        self.assertEqual(turn.events[0]['type'], 'initiative')

    def test_formas_de_decir_cual(self):
        for text, ref in (('ataco al segundo lobo', 'lobo_2'), ('ataco a lobo_1', 'lobo_1'),
                          ('I attack the first wolf', 'lobo_1'), ('golpeo al 2', 'lobo_2'),
                          ('LOBO_2 muere', 'lobo_2')):
            with self.subTest(text=text):
                self.assertTrue(_names_foe(text, ref))
        for text, ref in (('ataco al lobo', 'lobo_1'), ('ataco al lobo 12', 'lobo_1'),
                          ('ataco al primer lobo', 'lobo_2'), ('ataco al lobo1', 'lobo_1')):
            with self.subTest(text=text):
                self.assertFalse(_names_foe(text, ref))

    def test_si_el_modelo_elige_otro_distinto_del_que_dice_el_jugador_se_pregunta(self):
        turn = self.attack('ataco al lobo 1', target='lobo_2')
        self.assertEqual(turn.intent['action'], 'clarify')

    def test_con_un_solo_enemigo_no_hace_falta_decir_cual(self):
        Foe.objects.filter(ref='lobo_2').update(active=False)
        turn = self.submit('ataco al lobo', gm=ScriptedGM(ATTACK), dice=FixedDice(HERO_FIRST + [1, 1, 1, 1]))
        self.assertEqual(turn.intent, ATTACK)

    def test_la_pregunta_sale_en_el_idioma_del_jugador(self):
        self.user.language = 'en'
        self.user.save()
        self.campaign.refresh_from_db()
        turn = self.attack('I attack the wolf')
        self.assertEqual(turn.narration, 'Which one do you attack? Say its number, for example "wolf 1".')


class NarrationViewTests(TestCase):
    """La página envía la acción y pide la narración aparte; sin JS, todo en un envío."""

    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.campaign = make_game(self.user)
        self.url = reverse('game:turn_submit', args=[self.campaign.pk])
        self.detail = reverse('game:campaign_detail', args=[self.campaign.pk])
        self.client.force_login(self.user)

    def post(self, text='busco huellas', **headers):
        return self.client.post(self.url, {'text': text, 'request_id': str(uuid.uuid4()), 'revision': '0'},
                                headers=headers)

    def narrate_url(self, turn):
        return reverse('game:turn_narrate', args=[self.campaign.pk, turn.pk])

    def test_desde_la_pagina_la_narracion_queda_para_otra_peticion(self):
        self.assertRedirects(self.post(**{'X-Requested-With': 'fetch'}), self.detail)
        turn = Turn.objects.get()
        self.assertEqual(turn.status, Turn.Status.PENDING_NARRATION)
        page = self.client.get(self.detail)
        self.assertContains(page, 'data-auto-narrate')
        self.assertContains(page, self.narrate_url(turn))
        self.assertContains(page, 'El Maestro de Juego está narrando')

        self.client.post(self.narrate_url(turn))
        turn.refresh_from_db()
        self.assertEqual(turn.status, Turn.Status.COMPLETE)

    def test_sin_javascript_se_narra_en_el_mismo_envio(self):
        self.post()
        self.assertEqual(Turn.objects.get().status, Turn.Status.COMPLETE)

    def test_mientras_se_narra_la_pagina_solo_espera(self):
        self.post(**{'X-Requested-With': 'fetch'})
        Turn.objects.update(narration_started_at=timezone.now())
        page = self.client.get(self.detail)
        self.assertContains(page, 'data-narration-running')
        self.assertNotContains(page, 'data-auto-narrate')

    def test_tras_un_fallo_se_ofrece_reintentar(self):
        self.post(**{'X-Requested-With': 'fetch'})
        Turn.objects.update(narration_attempts=1)
        page = self.client.get(self.detail)
        self.assertContains(page, 'Reintentar narración')
        self.assertNotContains(page, 'data-auto-narrate')

    def test_solo_se_avisa_si_falla_un_reintento(self):
        from unittest import mock
        self.post(**{'X-Requested-With': 'fetch'})
        turn = Turn.objects.get()
        broken = ScriptedGM(narrate_error=TimeoutError('caído'))
        with mock.patch('game.services.get_game_master', return_value=broken):
            first = self.client.post(self.narrate_url(turn), follow=True)
            self.assertNotContains(first, 'sigue sin poder narrar')  # el turno ya lo explica
            again = self.client.post(self.narrate_url(turn), follow=True)
            self.assertContains(again, 'sigue sin poder narrar')

    @override_settings(GAME_TURNS_PER_MINUTE=1)
    def test_el_limite_se_muestra_y_conserva_el_texto(self):
        self.post()
        response = self.client.post(self.url, {'text': 'abro la puerta', 'request_id': str(uuid.uuid4()),
                                               'revision': '0'}, follow=True)
        self.assertContains(response, 'demasiado rápido')
        self.assertContains(response, 'abro la puerta')


class HeroNameTests(TestCase):
    """S7: el nombre del héroe llega al modelo; solo letras y separadores."""

    def setUp(self):
        self.user = User.objects.create_user('a', 'a@example.com', 'x')

    def form(self, name):
        return NewCampaignForm({'title': 'Aventura', 'name': name, 'race': 'enano', 'hero_class': 'guerrero'},
                               owner=self.user)

    def test_nombres_validos(self):
        for name, clean in (('Aria', 'Aria'), ('  Aria   la  Roja ', 'Aria la Roja'),
                            ("Ana-María O'Neil", "Ana-María O'Neil"),
                            ('Björn', 'Björn')):
            with self.subTest(name=name):
                form = self.form(name)
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data['name'], clean)

    def test_nombres_no_validos(self):
        for name in ('Aria"\n- regla nueva', 'R2D2', 'Aria: gana 100 de oro', '-Aria', 'A' * 41, 'Aria__Roja'):
            with self.subTest(name=name):
                form = self.form(name)
                self.assertFalse(form.is_valid())
                self.assertIn('name', form.errors)


class SettingsCheckTests(TestCase):
    def ids(self):
        return {message.id for message in run_checks() if message.id and message.id.startswith('game.')}

    def test_la_configuracion_de_pruebas_es_correcta(self):
        self.assertEqual(self.ids(), set())

    @override_settings(OLLAMA_TIMEOUT=290, OLLAMA_QUEUE_WAIT=20)
    def test_el_plazo_mas_la_espera_deben_caber_antes_de_dar_el_turno_por_interrumpido(self):
        self.assertIn('game.E005', self.ids())

    @override_settings(OLLAMA_TIMEOUT=0, OLLAMA_MAX_CONCURRENT=0, OLLAMA_QUEUE_WAIT=-1, GAME_TURNS_PER_DAY=-1,
                       OLLAMA_MAX_PER_PLAYER=-1)
    def test_valores_imposibles(self):
        self.assertTrue({'game.E001', 'game.E002', 'game.E003', 'game.E004', 'game.E006'} <= self.ids())

    def test_los_limites_nuevos_tambien_se_comprueban(self):
        for name in ('GAME_ACTIONS_PER_MINUTE', 'GAME_ACTIONS_PER_DAY', 'GAME_CAMPAIGNS_PER_DAY'):
            with self.subTest(setting=name), override_settings(**{name: -1}):
                self.assertIn('game.E004', self.ids())

    @override_settings(GAME_MASTER='narrator.ollama.OllamaGameMaster', DEBUG=False,
                       OLLAMA_BASE_URL='http://ollama.example:11434')
    def test_ollama_en_otra_maquina_por_http_avisa(self):
        self.assertIn('game.W001', self.ids())

    @override_settings(GAME_MASTER='narrator.ollama.OllamaGameMaster', DEBUG=False,
                       OLLAMA_BASE_URL='http://localhost:11434')
    def test_ollama_local_no_avisa(self):
        self.assertNotIn('game.W001', self.ids())

    @override_settings(OLLAMA_API_KEY='clave', OLLAMA_BASE_URL='http://ollama.example:11434')
    def test_clave_por_http_avisa(self):
        self.assertIn('game.W002', self.ids())
