"""Pantallas del juego: datos de presentación, borrador conservado y filtros de plantilla."""
import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from game.models import Turn
from game.scenes import DEFAULT_SCENE, SCENES, scene_for
from game.services import spawn_foe
from game.templatetags import game_ui
from game.test_turns import make_game
from game.views import CHAT_TURNS

User = get_user_model()


class DetailScreenTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.campaign = make_game(self.user)
        self.detail = reverse('game:campaign_detail', args=[self.campaign.pk])
        self.client.force_login(self.user)

    def test_la_partida_tiene_las_cinco_pestanas(self):
        response = self.client.get(self.detail)
        for name in ('chat', 'mundo', 'heroe', 'bolsa', 'diario'):
            self.assertContains(response, f'data-tab-panel="{name}"')
            self.assertContains(response, f'href="#{name}"')
        self.assertEqual(response.context['scene'], SCENES[DEFAULT_SCENE])

    def test_error_al_enviar_conserva_lo_escrito(self):
        stale = {'text': 'busco huellas', 'request_id': str(uuid.uuid4()), 'revision': '99'}
        response = self.client.post(reverse('game:turn_submit', args=[self.campaign.pk]), stale, follow=True)
        self.assertContains(response, '>busco huellas</textarea>')
        # El borrador se usa una sola vez.
        self.assertNotContains(self.client.get(self.detail), '>busco huellas</textarea>')

    def test_un_rechazo_no_se_repite_como_aviso(self):
        Turn.objects.create(
            campaign=self.campaign, request_id=uuid.uuid4(), player_text='vuelo', status='rejected',
            revision_seen=0, rejection_reason='No puedes volar.',
        )
        response = self.client.get(self.detail)
        self.assertContains(response, 'No puedes volar.', count=1)

    def test_la_cronica_recoge_los_hechos_notables(self):
        Turn.objects.create(
            campaign=self.campaign, request_id=uuid.uuid4(), player_text='ataco', status='complete',
            revision_seen=0, narration='Cae el lobo.',
            events=[{'type': 'foe_defeated', 'target': 'Lobo'}, {'type': 'xp', 'amount': 5},
                    {'type': 'level_up', 'level': 2, 'hp_gained': 3,
                     'hp_roll': {'dice': [3], 'text': '1d6 (3) = 3', 'total': 3}}],
        )
        response = self.client.get(self.detail)
        kinds = [entry['event']['type'] for entry in response.context['chronicle']]
        self.assertEqual(kinds, ['foe_defeated', 'level_up'])
        self.assertEqual(response.context['foes_defeated'], 1)
        self.assertContains(response, 'Derrotaste a lobo.')

    def test_en_combate_los_enemigos_van_antes_que_el_mapa(self):
        calm = self.client.get(self.detail).content.decode()
        self.assertLess(calm.index('class="world-map"'), calm.index('foes-panel'))
        self.assertIn('Todo está en calma', calm)

        spawn_foe(self.campaign, 'lobo')
        spawn_foe(self.campaign, 'lobo')
        fight = self.client.get(self.detail).content.decode()
        self.assertLess(fight.index('foes-panel--threat'), fight.index('class="world-map"'))
        # Dos enemigos iguales se distinguen por su número, también en los botones de ataque.
        self.assertIn('Atacar a lobo 1', fight)
        self.assertIn('Atacar a lobo 2', fight)
        # F7: el chip escribe lo que diría el jugador, sin el código interno, y la lista de
        # enemigos tampoco lo enseña.
        self.assertIn('data-fill="Ataco a lobo 2"', fight)
        self.assertNotIn('(lobo_2)', fight)
        self.assertNotIn('badge--code', fight)

    def test_el_chat_avisa_de_que_lo_anterior_esta_en_el_diario(self):
        """F5: el chat enseña las últimas CHAT_TURNS acciones y lo dice si hay más."""
        def add_turns(n):
            Turn.objects.bulk_create(
                Turn(campaign=self.campaign, request_id=uuid.uuid4(), player_text=f'paso {i}',
                     status='complete', revision_seen=0, narration='Sigues.') for i in range(n))

        add_turns(CHAT_TURNS)
        self.assertNotContains(self.client.get(self.detail), 'chat-log__older')
        add_turns(1)
        response = self.client.get(self.detail)
        self.assertContains(response, f'Aquí se ven tus {CHAT_TURNS} últimas acciones.')
        self.assertEqual(len(response.context['turns']), CHAT_TURNS)

    def test_las_horas_dicen_su_zona_y_el_js_las_pasa_a_la_local(self):
        """F8: sin JS se ve la hora del servidor con su zona; con JS, la del jugador."""
        turn = Turn.objects.create(
            campaign=self.campaign, request_id=uuid.uuid4(), player_text='miro', status='complete',
            revision_seen=0, narration='Nada.',
        )
        html = self.client.get(self.detail).content.decode()
        when = turn.created_at.strftime('%H:%M')
        self.assertIn(f'datetime="{turn.created_at.strftime("%Y-%m-%dT%H:%M:%S")}', html)  # ISO, para el JS
        self.assertRegex(html, rf'data-local-time="time">{when} UTC</time>')
        self.assertIn(f'<b>PX</b> {self.campaign.hero.xp} /', html)

    def test_la_escena_lleva_el_titulo_y_se_puede_plegar(self):
        response = self.client.get(self.detail)
        self.assertContains(response, '<h1 class="scene__title" id="titulo-chat">', html=False)
        self.assertContains(response, 'data-scene-toggle')


class SceneTests(TestCase):
    def test_escenario_desconocido_usa_el_inicial(self):
        self.assertEqual(scene_for('no_existe'), SCENES[DEFAULT_SCENE])


class GameFiltersTests(TestCase):
    def test_pct_se_limita_entre_0_y_100(self):
        self.assertEqual(game_ui.pct(5, 10), 50)
        self.assertEqual(game_ui.pct(-4, 12), 0)
        self.assertEqual(game_ui.pct(30, 10), 100)
        self.assertEqual(game_ui.pct(3, 0), 0)

    def test_segmentos_de_atributo(self):
        self.assertEqual(game_ui.segments(14), [True] * 5 + [False])
        self.assertEqual(game_ui.segments(30), [True] * 6)

    def test_modificador_de_una_tirada(self):
        self.assertEqual(game_ui.roll_mod({'dice': [4, 7], 'total': 14}), 3)
        self.assertEqual(game_ui.roll_mod({}), 0)

    def test_signed_y_nombres(self):
        self.assertEqual(game_ui.signed(2), '+2')
        self.assertEqual(game_ui.signed(-1), '-1')
        self.assertEqual(game_ui.skill_name('sigilo'), 'Sigilo')
        self.assertEqual(game_ui.crest('mago'), 'staff')

    def test_nombre_de_enemigo_con_numero(self):
        class FoeStub:
            def __init__(self, name, ref):
                self.name, self.ref = name, ref

        self.assertEqual(game_ui.foe_label(FoeStub('Lobo', 'lobo_2')), 'Lobo 2')
        self.assertEqual(game_ui.foe_label(FoeStub('Ogro', 'ogro')), 'Ogro')
        self.assertEqual(game_ui.foe_label(FoeStub('Lobo', 'lobo_alfa')), 'Lobo')
