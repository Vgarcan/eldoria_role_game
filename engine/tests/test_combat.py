"""Etapa 2: combate por rondas con iniciativa, varios enemigos, huida y coste en tiempo.

Todas las pruebas usan dados fijos: cada una dice qué dado sale en cada momento y comprueba
que no sobra ninguno, así el orden de las tiradas forma parte de lo que se prueba.
"""
import unittest
from dataclasses import replace

from engine.actions import (
    MODEL_DIFFICULTIES,
    STABILIZE,
    ActionError,
    Intent,
    IntentError,
    resolve_intent,
    validate_intent,
)
from engine.catalog import WEAPONS
from engine.character import (
    Attributes,
    Loadout,
    attack_profile,
    recalculated_mana,
    spend_attribute_points,
)
from engine.combat import turn_order
from engine.dice import DiceSpec, FixedDice
from engine.rules import AE_RULESET, Ruleset, resolve_attack
from engine.state import Combatant
from engine.tests.test_actions import hero, wolf


def play(dice_values, h, foes, intent, rules=AE_RULESET):
    """Resuelve una acción y comprueba que se han usado exactamente los dados previstos."""
    dice = FixedDice(dice_values)
    outcome = resolve_intent(dice, h, foes, intent, rules)
    assert dice.remaining == 0, f'sobran {dice.remaining} dados'
    return outcome


def types(outcome):
    return [e['type'] for e in outcome.events]


def advance(h, outcome):
    """Aplica el resultado al héroe, como hace el servicio al guardar el turno."""
    p = outcome.hero
    return replace(h, level=p.level, xp=p.xp, hp=p.hp, max_hp=p.max_hp, initiative=outcome.hero_initiative)


def attack(ref='lobo_1'):
    return Intent('attack', target_id=ref)


FLEE = Intent('flee')


class InitiativeTests(unittest.TestCase):
    def test_al_empezar_el_combate_todos_tiran_y_actuan_por_orden(self):
        # Iniciativa: Aria 5+5+1 = 11, lobo 1: 9+9 = 18, lobo 2: 2+2 = 4.
        # Lobo 1 impacta (6+6+3 = 15) y hace 3+1; Aria falla (1+1+4); lobo 2 falla (1+1+3).
        out = play([5, 5, 9, 9, 2, 2, 6, 6, 3, 1, 1, 1, 1],
                   hero(initiative=None), [wolf('lobo_1', initiative=None), wolf('lobo_2', initiative=None)],
                   attack())
        self.assertEqual(types(out), ['initiative', 'attack', 'attack', 'attack'])
        order = out.events[0]['order']
        self.assertEqual([(o['ref'], o['total']) for o in order], [('lobo_1', 18), (None, 11), ('lobo_2', 4)])
        self.assertEqual([o['name'] for o in order], ['Lobo', 'Aria', 'Lobo'])
        self.assertEqual(order[1]['roll']['dice'], [5, 5])
        # Cada ataque dice quién ataca a quién: dos lobos iguales se distinguen por su ref.
        self.assertEqual([(e['attacker_ref'], e['target_ref']) for e in out.events[1:]],
                         [('lobo_1', None), (None, 'lobo_1'), ('lobo_2', None)])
        self.assertEqual(out.hero.hp, 16)
        self.assertEqual(out.hero_initiative, 11)
        self.assertEqual([f.initiative for f in out.foes], [18, 4])
        self.assertEqual(out.elapsed_seconds, AE_RULESET.round_seconds)

    def test_la_iniciativa_se_conserva_entre_rondas(self):
        out = play([1, 1, 1, 1], hero(initiative=11), [wolf(initiative=18)], attack())
        self.assertNotIn('initiative', types(out))
        self.assertEqual(out.events[0]['attacker_ref'], 'lobo_1')  # el lobo sigue yendo primero
        self.assertEqual(out.hero_initiative, 11)

    def test_quien_se_une_al_combate_tira_al_empezar_la_ronda(self):
        # Solo tira el lobo 2 (3+3 = 6); el anuncio repite el orden completo.
        out = play([3, 3, 1, 1, 1, 1, 1, 1], hero(), [wolf('lobo_1'), wolf('lobo_2', initiative=None)], attack())
        order = out.events[0]['order']
        self.assertEqual([o['ref'] for o in order], [None, 'lobo_2', 'lobo_1'])
        self.assertEqual([o['roll'] is not None for o in order], [False, True, False])
        self.assertEqual(out.foes[1].initiative, 6)

    def test_el_bono_de_iniciativa_del_monstruo_cuenta(self):
        rapido = replace(wolf(initiative=None), initiative_bonus=5)
        out = play([1, 1, 1, 1, 1, 1, 1, 1], hero(initiative=None), [rapido], attack())
        self.assertEqual([(o['ref'], o['total']) for o in out.events[0]['order']], [('lobo_1', 7), (None, 3)])

    def test_a_igual_iniciativa_va_antes_el_heroe_y_luego_el_enemigo_que_aparecio_antes(self):
        self.assertEqual(turn_order(10, [wolf(initiative=10)]), (None, 'lobo_1'))
        self.assertEqual(turn_order(5, [wolf('lobo_2', initiative=12), wolf('lobo_1', initiative=12)]),
                         ('lobo_2', 'lobo_1', None))

    def test_los_caidos_no_entran_en_el_orden(self):
        self.assertEqual(turn_order(5, [wolf('lobo_1', hp=0, initiative=20), wolf('lobo_2', initiative=1)]),
                         (None, 'lobo_2'))

    def test_sin_enemigos_en_pie_nadie_conserva_la_iniciativa(self):
        out = play([5, 6], hero(initiative=14), [], Intent('skill_check', skill='sigilo'))
        self.assertIsNone(out.hero_initiative)


class RoundTests(unittest.TestCase):
    def test_todos_los_enemigos_en_pie_atacan(self):
        # Aria falla; los dos lobos impactan: 3+1 y 2+1.
        out = play([1, 1, 6, 6, 3, 6, 6, 2], hero(), [wolf('lobo_1'), wolf('lobo_2')], attack())
        self.assertEqual([e['attacker_ref'] for e in out.events], [None, 'lobo_1', 'lobo_2'])
        self.assertEqual(out.hero.hp, 20 - 4 - 3)

    def test_si_el_heroe_cae_los_demas_enemigos_ya_no_actuan(self):
        # Los lobos van antes; el primero deja a Aria en −3 y el segundo ya no ataca.
        out = play([6, 6, 3], hero(hp=1, initiative=5), [wolf('lobo_1', initiative=10), wolf('lobo_2', initiative=8)],
                   attack())
        self.assertEqual(types(out), ['attack', 'hero_down'])
        self.assertEqual(out.hero.hp, -3)
        self.assertEqual(out.hero_initiative, 5)  # el combate sigue: los lobos están en pie

    def test_un_enemigo_derrotado_antes_de_su_turno_no_actua(self):
        # Crítico de Aria (10+9): 8+3 = 11 al lobo 1, que tenía 2 PV. El lobo 2 falla.
        out = play([10, 9, 1, 1], hero(), [wolf('lobo_1', hp=2, initiative=1), wolf('lobo_2', initiative=1)],
                   attack())
        self.assertEqual(types(out), ['attack', 'foe_defeated', 'attack', 'xp'])
        self.assertEqual(out.events[1]['ref'], 'lobo_1')
        self.assertEqual(out.events[2]['attacker_ref'], 'lobo_2')
        self.assertEqual(out.defeated, ('lobo_1',))
        self.assertEqual(out.hero_initiative, 20)

    def test_al_derrotar_al_ultimo_enemigo_acaba_el_combate(self):
        out = play([10, 9], hero(), [wolf(hp=2)], attack())
        self.assertEqual(out.defeated, ('lobo_1',))
        self.assertIsNone(out.hero_initiative)
        self.assertEqual(out.events[-1], {'type': 'xp', 'amount': 3})

    def test_con_acciones_extra_ataca_al_siguiente_enemigo_en_pie(self):
        # Nivel 5: dos ataques. El primero derriba al lobo 1; el segundo va al lobo 2.
        out = play([10, 9, 10, 9], hero(level=5), [wolf('lobo_1', hp=2), wolf('lobo_2', hp=2)], attack())
        self.assertEqual(types(out), ['attack', 'foe_defeated', 'attack', 'foe_defeated', 'xp'])
        self.assertEqual([e.get('target_ref') for e in out.events[:3:2]], ['lobo_1', 'lobo_2'])
        self.assertEqual(out.defeated, ('lobo_1', 'lobo_2'))
        self.assertEqual(out.events[-1]['amount'], 6)

    def test_las_acciones_extra_sobran_si_ya_no_queda_nadie(self):
        out = play([10, 9], hero(level=5), [wolf(hp=2)], attack())
        self.assertEqual(types(out), ['attack', 'foe_defeated', 'xp'])

    def test_una_prueba_en_combate_gasta_la_ronda_y_los_enemigos_atacan(self):
        out = play([5, 6, 1, 1], hero(), [wolf()], Intent('skill_check', skill='sigilo'))
        self.assertEqual(types(out), ['skill_check', 'attack'])
        self.assertEqual(out.elapsed_seconds, AE_RULESET.round_seconds)
        self.assertEqual(out.hero_initiative, 20)

    def test_conversar_en_combate_no_gasta_la_ronda(self):
        for intent in (Intent('converse'), Intent('clarify', clarification='¿A cuál?')):
            with self.subTest(action=intent.action):
                out = play([], hero(), [wolf()], intent)
                self.assertEqual(out.events, ())
                self.assertFalse(out.state_changed)
                self.assertEqual(out.elapsed_seconds, 0)
                self.assertEqual(out.hero_initiative, 20)

    def test_si_cae_en_la_ronda_en_que_sube_de_nivel_no_recobra_el_sentido(self):
        # Aria (9 PX, 1 PV) derrota al lobo 1 y el lobo 2 la deja en −6 con un crítico (6+1).
        # Sube a nivel 2 (+4+2 PV máximos) pero sigue moribunda.
        out = play([10, 9, 10, 9, 4], hero(hp=1, xp=9),
                   [wolf('lobo_1', hp=2, initiative=10), wolf('lobo_2', initiative=1)], attack())
        self.assertEqual(types(out), ['attack', 'foe_defeated', 'attack', 'hero_down', 'xp', 'level_up'])
        self.assertEqual((out.hero.level, out.hero.hp, out.hero.max_hp), (2, -6, 26))


class FleeTests(unittest.TestCase):
    def test_huir_con_exito_deja_atras_a_los_enemigos_sin_dano_ni_px(self):
        # Atletismo: DES +1. 7+7+1 = 15 contra 15.
        out = play([7, 7], hero(), [wolf('lobo_1'), wolf('lobo_2')], FLEE)
        self.assertEqual(types(out), ['flee'])
        ev = out.events[0]
        self.assertEqual((ev['skill'], ev['bonus'], ev['difficulty'], ev['success']), ('atletismo', 1, 15, True))
        self.assertEqual(out.fled, ('lobo_1', 'lobo_2'))
        self.assertEqual(out.defeated, ())
        self.assertEqual(out.hero.hp, 20)
        self.assertIsNone(out.hero_initiative)
        self.assertEqual(out.elapsed_seconds, AE_RULESET.round_seconds)

    def test_solo_se_quedan_atras_los_que_siguen_en_pie(self):
        out = play([7, 7], hero(), [wolf('lobo_1', hp=0), wolf('lobo_2')], FLEE)
        self.assertEqual(out.fled, ('lobo_2',))

    def test_si_falla_pierde_la_ronda_y_atacan_todos(self):
        out = play([1, 1, 6, 6, 3, 6, 6, 2], hero(), [wolf('lobo_1'), wolf('lobo_2')], FLEE)
        self.assertEqual(types(out), ['flee', 'attack', 'attack'])
        self.assertFalse(out.events[0]['success'])
        self.assertEqual([e['attacker_ref'] for e in out.events[1:]], ['lobo_1', 'lobo_2'])
        self.assertEqual(out.fled, ())
        self.assertEqual(out.hero.hp, 13)
        self.assertEqual(out.hero_initiative, 20)

    def test_huir_al_empezar_el_combate_tira_la_iniciativa_si_falla(self):
        out = play([1, 1, 5, 5, 2, 2, 1, 1], hero(initiative=None), [wolf(initiative=None)], FLEE)
        self.assertEqual(types(out), ['flee', 'initiative', 'attack'])

    def test_sin_combate_no_se_puede_huir(self):
        for foes in ([], [wolf(hp=0)]):
            with self.subTest(foes=len(foes)):
                with self.assertRaises(ActionError) as ctx:
                    play([], hero(), foes, FLEE)
                self.assertEqual(ctx.exception.code, 'no_combat')

    def test_la_dificultad_de_huir_sale_del_reglamento(self):
        out = play([7, 7, 1, 1], hero(), [wolf()], FLEE, rules=Ruleset(flee_dc=20))
        self.assertEqual((out.events[0]['difficulty'], out.events[0]['success']), (20, False))


class TwoWolvesScenarioTests(unittest.TestCase):
    """Criterio de la Etapa 2: un combate contra dos lobos con iniciativa y una huida."""

    def test_combate_contra_dos_lobos_y_huida(self):
        aria = hero(initiative=None)
        foes = [wolf('lobo_1', initiative=None), wolf('lobo_2', initiative=None)]

        # Ronda 1. Iniciativa: lobo 1 18, Aria 11, lobo 2 4.
        # Lobo 1 impacta (15) y hace 3+1; Aria impacta al lobo 1 (6+6+4 = 16) y hace 5+3;
        # lobo 2 falla.
        out = play([5, 5, 9, 9, 2, 2, 6, 6, 3, 6, 6, 5, 1, 1], aria, foes, attack('lobo_1'))
        self.assertEqual(types(out), ['initiative', 'attack', 'attack', 'attack'])
        self.assertEqual([f.combatant.hp for f in out.foes], [5, 13])
        aria, foes = advance(aria, out), list(out.foes)
        self.assertEqual((aria.hp, aria.initiative), (16, 11))

        # Ronda 2. Aria intenta huir y falla (1+1+1); lobo 1 falla (13), lobo 2 impacta y hace 1+1.
        out = play([1, 1, 5, 5, 6, 6, 1], aria, foes, FLEE)
        self.assertEqual(types(out), ['flee', 'attack', 'attack'])
        self.assertEqual([e['attacker_ref'] for e in out.events[1:]], ['lobo_1', 'lobo_2'])
        aria, foes = advance(aria, out), list(out.foes)
        self.assertEqual((aria.hp, aria.initiative), (14, 11))

        # Ronda 3. Huye (8+7+1 = 16): los dos lobos se quedan atrás, sin daño ni PX.
        out = play([8, 7], aria, foes, FLEE)
        self.assertEqual(out.fled, ('lobo_1', 'lobo_2'))
        self.assertEqual((out.hero.hp, out.hero.xp), (14, 0))
        aria = advance(aria, out)
        self.assertIsNone(aria.initiative)

        # Fuera del combate ya puede descansar.
        out = play([], aria, [], Intent('rest'))
        self.assertEqual(out.hero.hp, 20)


class ElapsedTimeTests(unittest.TestCase):
    def test_cada_resultado_dice_cuanto_tiempo_pasa(self):
        rules = AE_RULESET
        cases = [
            ('conversar', [], hero(), [], Intent('converse'), 0),
            ('aclarar', [], hero(), [], Intent('clarify', clarification='¿Qué?'), 0),
            ('prueba fuera de combate', [5, 6], hero(), [], Intent('skill_check', skill='sigilo'),
             rules.skill_check_seconds),
            ('prueba en combate', [5, 6, 1, 1], hero(), [wolf()], Intent('skill_check', skill='sigilo'),
             rules.round_seconds),
            ('atacar', [1, 1, 1, 1], hero(), [wolf()], attack(), rules.round_seconds),
            ('huir', [7, 7], hero(), [wolf()], FLEE, rules.round_seconds),
            ('estabilizarse', [5, 5], hero(hp=-2), [wolf()], Intent(STABILIZE), rules.round_seconds),
            ('descansar', [], hero(hp=10), [], Intent('rest'), rules.rest_seconds),
        ]
        for name, dice, h, foes, intent, seconds in cases:
            with self.subTest(name):
                self.assertEqual(play(dice, h, foes, intent).elapsed_seconds, seconds)

    def test_los_tiempos_salen_del_reglamento(self):
        out = play([1, 1, 1, 1], hero(), [wolf()], attack(), rules=Ruleset(round_seconds=10))
        self.assertEqual(out.elapsed_seconds, 10)


class DifficultyTests(unittest.TestCase):
    """S7: la dificultad la decide el motor; el modelo solo puede subirla."""

    def proposed(self, difficulty, rules=AE_RULESET):
        raw = {'action': 'skill_check', 'skill': 'buscar'}
        if difficulty is not None:
            raw['difficulty'] = difficulty
        return validate_intent(raw, rules).difficulty

    def test_el_modelo_no_puede_bajarla(self):
        self.assertEqual(self.proposed(10), 15)

    def test_el_modelo_puede_dejarla_o_subirla(self):
        self.assertEqual((self.proposed(None), self.proposed(15), self.proposed(20)), (15, 15, 20))

    def test_una_dificultad_inventada_se_rechaza(self):
        for value in (12, 25, '15', True, 15.0):
            with self.subTest(value=value):
                with self.assertRaises(IntentError):
                    self.proposed(value)

    def test_la_dificultad_normal_sale_del_reglamento(self):
        hard = Ruleset(default_difficulty=20)
        self.assertEqual((self.proposed(None, hard), self.proposed(10, hard)), (20, 20))

    def test_el_esquema_del_modelo_solo_ofrece_normal_y_dificil(self):
        self.assertEqual(MODEL_DIFFICULTIES, (15, 20))


class M13Tests(unittest.TestCase):
    """Interpretaciones de M13 (docs/reglas_aventuras_epicas.md)."""

    def test_arma_ligera_con_empate_usa_fue(self):
        p = attack_profile(Attributes(14, 15, 10), 1, 'guerrero', WEAPONS['daga'])  # FUE +2, DES +2
        self.assertEqual((p.attack_bonus, p.damage), (2 + 1 + 1, DiceSpec(1, 6, 2 + 1)))

    def test_la_des_en_armas_ligeras_es_solo_de_algunas_clases(self):
        p = attack_profile(Attributes(10, 16, 10), 1, 'mago', WEAPONS['daga'])
        self.assertEqual((p.attack_bonus, p.damage), (0 + 1, DiceSpec(1, 6, 0)))

    def test_a_dos_manos_solo_se_dobla_una_fue_positiva(self):
        cases = [((14, 10, 10), 2 * 2 + 1), ((10, 10, 10), 0 + 1), ((8, 10, 10), -1 + 1)]
        for attrs, modifier in cases:
            with self.subTest(fue=attrs[0]):
                p = attack_profile(Attributes(*attrs), 1, 'guerrero', WEAPONS['mandoble'])
                self.assertEqual(p.damage, DiceSpec(1, 12, modifier))

    def test_un_impacto_hace_al_menos_1_de_dano(self):
        weak = Combatant('Rata', 3, 3, 10, 20, DiceSpec(1, 4, -3))
        result = resolve_attack(FixedDice([1, 1, 1]), weak, Combatant('Aria', 20, 20, 15, 4, DiceSpec(1, 8, 3)))
        self.assertTrue(result.hit)
        self.assertEqual((result.damage_roll.total, result.damage), (-2, 1))

    def test_el_dano_minimo_sale_del_reglamento(self):
        weak = Combatant('Rata', 3, 3, 10, 20, DiceSpec(1, 4, -3))
        result = resolve_attack(FixedDice([1, 1, 1]), weak, Combatant('Aria', 20, 20, 15, 4, DiceSpec(1, 8, 3)),
                                Ruleset(min_damage=2))
        self.assertEqual(result.damage, 2)


class RulesetTests(unittest.TestCase):
    def test_los_campos_nuevos_se_validan(self):
        for kwargs in ({'round_seconds': 0}, {'skill_check_seconds': 0}, {'rest_seconds': -1},
                       {'min_damage': 0}, {'class_bonus_every': 0}, {'default_difficulty': 12},
                       {'flee_dc': 0}, {'stabilize_dc': '10'}, {'flee_dc': True},
                       {'hero_dies_at': 1}, {'monster_dies_at': -20}):
            with self.subTest(**kwargs):
                with self.assertRaises(ValueError):
                    Ruleset(**kwargs)

    def test_el_reglamento_de_ae(self):
        r = AE_RULESET
        self.assertEqual((r.default_difficulty, r.flee_dc, r.stabilize_dc), (15, 15, 10))
        self.assertEqual((r.round_seconds, r.min_damage, r.hero_dies_at, r.monster_dies_at), (6, 1, -10, 0))


class LoadoutTests(unittest.TestCase):
    def test_el_equipo_se_valida(self):
        for kwargs in ({'armor': 'mithril'}, {'shield': 'torre'}, {'weapon': 'lanzallamas'},
                       {'weapon': 'mandoble', 'shield': 'pequeno'}):
            with self.subTest(**kwargs):
                with self.assertRaises(ValueError):
                    Loadout(**kwargs)

    def test_sin_arma_se_pelea_con_los_punos(self):
        self.assertEqual(Loadout().weapon_def.key, 'pelea')

    def test_el_motor_deriva_ca_ataque_y_dano_del_equipo(self):
        self.assertEqual(hero().combatant, Combatant('Aria', 20, 20, 15, 4, DiceSpec(1, 8, 3), dies_at=-10))
        bare = hero(loadout=Loadout()).combatant
        self.assertEqual((bare.armor_class, bare.attack_bonus, bare.damage), (11, 4, DiceSpec(1, 4, 3)))

    def test_el_estado_del_heroe_exige_un_loadout(self):
        with self.assertRaises(ValueError):
            hero(loadout=('cuero', None, 'daga'))

    def test_la_iniciativa_es_un_entero_o_nada(self):
        for value in ('5', 5.0, True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    hero(initiative=value)


class AttributePointTests(unittest.TestCase):
    def test_repartir_puntos_de_atributo(self):
        attrs, spent = spend_attribute_points(Attributes(14, 12, 10), {'fue': 1, 'men': 2}, 3)
        self.assertEqual((attrs, spent), (Attributes(15, 12, 12), 3))

    def test_se_puede_dejar_puntos_sin_gastar(self):
        self.assertEqual(spend_attribute_points(Attributes(14, 12, 10), {'des': 1}, 2)[1], 1)

    def test_entradas_invalidas(self):
        for increases in ({'fue': 2}, {'suerte': 1}, {'fue': -1}, {'fue': True}, {'fue': 1.0}):
            with self.subTest(increases=increases):
                with self.assertRaises(ValueError):
                    spend_attribute_points(Attributes(14, 12, 10), increases, 1)

    def test_el_mana_acompana_a_la_mente(self):
        # Mago: maná = MEN + bono de MEN × nivel. MEN 14 → 16; MEN 16 → 19.
        self.assertEqual(recalculated_mana('mago', Attributes(10, 10, 16), 1, 10, 16), (13, 19))
        self.assertEqual(recalculated_mana('mago', Attributes(10, 10, 12), 1, 2, 16), (0, 13))
        self.assertEqual(recalculated_mana('guerrero', Attributes(10, 10, 16), 1, 0, 0), (0, 0))


if __name__ == '__main__':
    unittest.main()
