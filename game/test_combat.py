"""Etapa 2 en la aplicación: iniciativa y huida guardadas, reloj de juego y puntos de atributo."""
import uuid
from dataclasses import replace
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from engine.bestiary import MONSTERS
from engine.dice import FixedDice
from game.forms import AttributePointsForm
from game.models import Foe, Hero, Turn
from game.services import spawn_foe, submit_turn
from game.templatetags import game_ui
from game.test_turns import ATTACK, HERO_FIRST, ScriptedGM, make_game

User = get_user_model()
FLEE = {'action': 'flee'}
# Héroe de make_game: guerrero FUE 14, DES 12 (Atletismo +1), CA 18, ataque +4.


class GameTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.campaign = make_game(self.user)
        self.detail = reverse('game:campaign_detail', args=[self.campaign.pk])

    def play(self, intent, dice, text='...'):
        self.campaign.refresh_from_db()
        turn = submit_turn(self.campaign, request_id=uuid.uuid4(), text=text,
                           expected_revision=self.campaign.revision, gm=ScriptedGM(intent), dice=FixedDice(dice))
        self.campaign.refresh_from_db()
        return turn

    def foes(self):
        return {f.ref: f for f in Foe.objects.filter(campaign=self.campaign)}

    @staticmethod
    def types(turn):
        return [e['type'] for e in turn.events]


class InitiativePersistenceTests(GameTestCase):
    def test_la_iniciativa_se_guarda_y_dura_todo_el_combate(self):
        spawn_foe(self.campaign, 'lobo')
        spawn_foe(self.campaign, 'lobo')
        # Iniciativa: Aria 10+10+1 = 21, lobo 1: 1+1 = 2, lobo 2: 2+2 = 4. Después fallan todos.
        turn = self.play(ATTACK, [10, 10, 1, 1, 2, 2] + [1, 1] * 3, 'ataco al lobo 1')
        self.assertEqual(self.types(turn), ['initiative', 'attack', 'attack', 'attack'])
        self.assertIn('Aria (21), Lobo 2 (4), Lobo 1 (2)', turn.narration)
        self.assertEqual(Hero.objects.get().initiative, 21)
        self.assertEqual({ref: f.initiative for ref, f in self.foes().items()}, {'lobo_1': 2, 'lobo_2': 4})

        turn = self.play(ATTACK, [1, 1] * 3, 'ataco al lobo 1')  # segunda ronda: nadie vuelve a tirar
        self.assertEqual(self.types(turn), ['attack', 'attack', 'attack'])
        self.assertEqual([e['attacker_ref'] for e in turn.events], [None, 'lobo_2', 'lobo_1'])

    def test_al_acabar_el_combate_nadie_conserva_la_iniciativa(self):
        spawn_foe(self.campaign, 'lobo')
        Foe.objects.update(hp=1)
        self.play(ATTACK, HERO_FIRST + [9, 10])
        foe = Foe.objects.get()
        self.assertEqual((foe.active, foe.initiative), (False, None))
        self.assertIsNone(Hero.objects.get().initiative)

    def test_el_bono_de_iniciativa_del_bestiario_llega_al_enemigo(self):
        rapido = replace(MONSTERS['lobo'], initiative_bonus=3)
        with mock.patch.dict(MONSTERS, {'lobo': rapido}):
            foe = spawn_foe(self.campaign, 'lobo')
        self.assertEqual(foe.initiative_bonus, 3)
        self.assertEqual(foe.to_state().initiative_bonus, 3)

    def test_subir_a_nivel_3_da_un_punto_de_atributo(self):
        Hero.objects.update(level=2, xp=19)
        spawn_foe(self.campaign, 'lobo')
        Foe.objects.update(hp=1)
        self.play(ATTACK, HERO_FIRST + [9, 10, 4])
        hero = Hero.objects.get()
        self.assertEqual((hero.level, hero.attribute_points), (3, 1))


class FleeTurnTests(GameTestCase):
    def test_huir_con_exito_saca_a_los_enemigos_de_la_escena_sin_px(self):
        spawn_foe(self.campaign, 'lobo')
        spawn_foe(self.campaign, 'lobo')
        turn = self.play(FLEE, [7, 7], 'huyo')  # 7+7+1 = 15 contra 15
        self.assertEqual(turn.status, Turn.Status.COMPLETE)
        self.assertEqual(self.types(turn), ['flee'])
        self.assertIn('logra escapar', turn.narration)
        self.assertTrue(all(not f.active and f.initiative is None for f in self.foes().values()))
        hero = Hero.objects.get()
        self.assertEqual((hero.hp, hero.xp, hero.initiative), (20, 0, None))
        self.assertEqual(self.campaign.revision, 3)
        self.assertEqual(self.campaign.elapsed_seconds, 6)

    def test_huir_sin_exito_pierde_la_ronda(self):
        spawn_foe(self.campaign, 'lobo')
        # Falla (1+1+1); iniciativa (el héroe primero, pero ya ha gastado su acción);
        # el lobo impacta (10+5+3 = 18 contra CA 18) y hace 3+1.
        turn = self.play(FLEE, [1, 1] + HERO_FIRST + [10, 5, 3], 'huyo')
        self.assertEqual(self.types(turn), ['flee', 'initiative', 'attack'])
        self.assertIn('no lo consigue', turn.narration)
        foe = Foe.objects.get()
        self.assertEqual((foe.active, foe.initiative), (True, 2))
        hero = Hero.objects.get()
        self.assertEqual((hero.hp, hero.initiative), (16, 21))

    def test_sin_combate_no_se_puede_huir(self):
        turn = self.play(FLEE, [], 'huyo')
        self.assertEqual(turn.status, Turn.Status.REJECTED)
        self.assertEqual(turn.rejection_reason, 'No hay ningún combate del que huir.')
        self.assertEqual(self.campaign.revision, 0)


class GameClockTests(GameTestCase):
    def test_cada_accion_hace_pasar_su_tiempo(self):
        self.play({'action': 'converse'}, [])
        self.assertEqual(self.campaign.elapsed_seconds, 0)
        self.play({'action': 'skill_check', 'skill': 'buscar'}, [5, 6])
        self.assertEqual(self.campaign.elapsed_seconds, 600)
        spawn_foe(self.campaign, 'lobo')
        self.play(ATTACK, HERO_FIRST + [1, 1, 1, 1])
        self.assertEqual(self.campaign.elapsed_seconds, 606)
        rejected = self.play({'action': 'rest'}, [])  # con enemigos cerca: rechazada, no pasa el tiempo
        self.assertEqual(rejected.status, Turn.Status.REJECTED)
        self.assertEqual(self.campaign.elapsed_seconds, 606)

    def test_el_reloj_se_muestra_en_la_escena(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(self.detail), 'Día 1, 08:00')
        self.campaign.elapsed_seconds = 24 * 3600 + 3600 + 600
        self.campaign.save()
        self.assertContains(self.client.get(self.detail), 'Día 2, 09:10')

    def test_filtro_game_clock(self):
        self.assertEqual(game_ui.game_clock(0), {'day': 1, 'time': '08:00'})
        self.assertEqual(game_ui.game_clock(None), {'day': 1, 'time': '08:00'})
        self.assertEqual(game_ui.game_clock(16 * 3600), {'day': 2, 'time': '00:00'})
        self.assertEqual(game_ui.game_clock(16 * 3600 - 1), {'day': 1, 'time': '23:59'})

    def test_filtro_numbered(self):
        self.assertEqual(game_ui.numbered('Lobo', 'lobo_2'), 'Lobo 2')
        self.assertEqual(game_ui.numbered('Aria', None), 'Aria')
        self.assertEqual(game_ui.numbered('Lobo', ''), 'Lobo')
        self.assertEqual(game_ui.numbered('Jefe', 'jefe'), 'Jefe')


class CombatScreenTests(GameTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def test_en_combate_se_ofrece_huir_y_fuera_descansar(self):
        page = self.client.get(self.detail)
        self.assertContains(page, 'Descanso un rato para recuperar fuerzas')
        self.assertNotContains(page, 'Intento huir del combate')
        spawn_foe(self.campaign, 'lobo')
        page = self.client.get(self.detail)
        self.assertContains(page, 'Intento huir del combate')
        self.assertNotContains(page, 'Descanso un rato para recuperar fuerzas')

    def test_iniciativa_y_ataques_distinguen_a_dos_enemigos_iguales(self):
        spawn_foe(self.campaign, 'lobo')
        spawn_foe(self.campaign, 'lobo')
        # Iniciativa: Aria 1+1+1 = 3, lobo 1: 2, lobo 2: 20. Todos fallan.
        self.play(ATTACK, [1, 1, 1, 1, 10, 10] + [1, 1] * 3, 'ataco a lobo 1 (lobo_1)')
        page = self.client.get(self.detail)
        self.assertContains(page, 'Lobo 2 (20) · Aria (3) · Lobo 1 (2)')
        self.assertContains(page, 'Lobo 2 ataca a Aria')
        self.assertContains(page, 'Aria ataca a Lobo 1')

    def test_la_huida_se_muestra(self):
        spawn_foe(self.campaign, 'lobo')
        self.play(FLEE, [7, 7], 'huyo')
        page = self.client.get(self.detail)
        self.assertContains(page, 'Escapas')
        self.assertContains(page, 'Descanso un rato para recuperar fuerzas')  # ya no hay combate

    def test_los_turnos_de_antes_de_la_etapa_2_se_siguen_viendo(self):
        Turn.objects.create(
            campaign=self.campaign, request_id=uuid.uuid4(), player_text='ataco', status='complete',
            revision_seen=0, narration='El lobo falla.',
            events=[{'type': 'attack', 'attacker': 'Lobo', 'target': 'Aria',
                     'roll': {'dice': [1, 1], 'text': '2d10 (1+1) +3 = 5', 'total': 5}, 'target_ac': 18,
                     'critical': False, 'hit': False, 'damage_roll': None, 'damage': 0, 'target_hp_after': 20},
                    {'type': 'foe_defeated', 'target': 'Lobo'}],
        )
        page = self.client.get(self.detail)
        self.assertContains(page, 'Lobo ataca a Aria')
        self.assertContains(page, 'Lobo derrotado')


class AttributePointsViewTests(GameTestCase):
    def setUp(self):
        super().setUp()
        Hero.objects.update(attribute_points=2)
        self.url = reverse('game:hero_attributes', args=[self.campaign.pk])
        self.client.force_login(self.user)

    def hero(self):
        return Hero.objects.get(campaign=self.campaign)

    def test_la_pantalla_muestra_los_tres_atributos(self):
        response = self.client.get(self.url)
        for name in ('Fuerza', 'Destreza', 'Mente'):
            self.assertContains(response, name)
        self.assertEqual(len(response.context['rows']), 3)

    def test_repartir_puntos_cambia_lo_que_calcula_el_motor(self):
        before = self.hero()
        response = self.client.post(self.url, {'fue': 1, 'des': 1})
        self.assertRedirects(response, self.detail)
        hero = self.hero()
        self.assertEqual((hero.strength, hero.dexterity, hero.attribute_points), (15, 13, 0))
        self.assertEqual(hero.max_hp, before.max_hp)  # la salud máxima no se recalcula
        # FUE 15 sigue en +2; DES 13 sigue en +1: ni ataque ni CA cambian todavía.
        self.assertEqual((hero.attack.attack_bonus, hero.armor_class), (4, 18))

    def test_subir_un_bono_mejora_ataque_y_armadura(self):
        self.client.post(self.url, {'fue': 2})
        self.assertEqual(self.hero().attack.attack_bonus, 5)
        Hero.objects.update(attribute_points=2)
        self.client.post(self.url, {'des': 2})
        self.assertEqual(self.hero().armor_class, 19)

    def test_no_se_pueden_gastar_mas_puntos_de_los_que_hay(self):
        response = self.client.post(self.url, {'fue': 1, 'des': 2})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Has repartido más puntos de los que tienes (2).')
        hero = self.hero()
        self.assertEqual((hero.strength, hero.dexterity, hero.attribute_points), (14, 12, 2))

    def test_rechaza_negativos_y_envio_vacio(self):
        for data in ({'fue': -1}, {}):
            with self.subTest(data=data):
                self.assertEqual(self.client.post(self.url, data).status_code, 200)
        self.assertEqual(self.hero().attribute_points, 2)

    def test_el_mana_acompana_a_la_mente(self):
        Hero.objects.update(hero_class='mago', mind=15, mp=10, max_mp=17, attribute_points=1)
        self.client.post(self.url, {'men': 1})
        hero = self.hero()
        self.assertEqual((hero.mind, hero.max_mp, hero.mp), (16, 19, 12))

    def test_dos_envios_simultaneos_no_gastan_dos_veces(self):
        hero = self.hero()
        first = AttributePointsForm({'fue': 2}, hero=hero)
        second = AttributePointsForm({'fue': 2}, hero=hero)  # leído antes de que el primero guarde
        self.assertTrue(first.is_valid() and second.is_valid())
        self.assertIsNotNone(first.save())
        self.assertIsNone(second.save())
        hero.refresh_from_db()
        self.assertEqual((hero.strength, hero.attribute_points), (16, 0))

    def test_doble_envio_en_la_vista(self):
        with mock.patch.object(AttributePointsForm, 'save', return_value=None):
            response = self.client.post(self.url, {'fue': 1}, follow=True)
        self.assertContains(response, 'Esos puntos ya estaban repartidos.')

    def test_la_ficha_avisa_de_los_puntos_pendientes(self):
        page = self.client.get(self.detail)
        self.assertContains(page, '2 puntos de atributo por repartir')
        self.assertContains(page, f'href="{self.url}"')
        Hero.objects.update(attribute_points=0)
        self.assertNotContains(self.client.get(self.detail), f'href="{self.url}"')

    def test_otro_usuario_recibe_404_y_anonimo_va_al_login(self):
        other = User.objects.create_user('b', 'b@example.com', 'x')
        self.client.force_login(other)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url, {'fue': 1}).status_code, 404)
        self.client.logout()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('account_login'), response.url)
        self.assertEqual(self.hero().attribute_points, 2)
