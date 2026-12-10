"""Etapa 1 del roadmap: fallos del motor de la auditoría (M1–M9). Cada prueba falla sin su arreglo."""
import unittest
from unittest import mock

from engine import actions
from engine.actions import ActionError, EngineError, Intent, IntentError, resolve_intent, validate_intent
from engine.catalog import CLASSES
from engine.character import Attributes, hero_max_mana, roll_attribute
from engine.dice import DiceSpec, FixedDice
from engine.rules import Ruleset, grant_xp
from engine.state import HERO_DIES_AT, Combatant, FoeState, HeroProgress
from engine.tests.test_actions import hero, wolf


def brute(ref='ogro_1', hp=30):
    """Enemigo que pega muy fuerte: para llevar al héroe más allá de la muerte."""
    return FoeState.monster(ref, name='Ogro', hp=hp, max_hp=30, armor_class=10, attack_bonus=10,
                            damage=DiceSpec(3, 10, 20), xp_reward=5, initiative=1)


class IntentValidationTests(unittest.TestCase):
    """M3, M9: no puede existir una intención inválida."""

    def test_dificultades_que_no_son_enteros_se_rechazan(self):
        for difficulty in (15.0, True, '15', 12):
            with self.subTest(difficulty=difficulty):
                with self.assertRaises(IntentError):
                    validate_intent({'action': 'skill_check', 'skill': 'buscar', 'difficulty': difficulty})

    def test_una_lista_como_habilidad_es_un_error_del_esquema_no_un_typeerror(self):
        with self.assertRaises(IntentError):
            validate_intent({'action': 'skill_check', 'skill': ['buscar']})

    def test_no_se_puede_construir_una_intencion_invalida(self):
        for kwargs in ({'action': 'fly'}, {'action': 'flee', 'target_id': 'lobo_1'},
                       {'action': 'skill_check', 'skill': 'volar'},
                       {'action': 'attack'}, {'action': 'rest', 'target_id': 'lobo_1'},
                       {'action': 'skill_check', 'skill': 'buscar', 'difficulty': None, 'target_id': 'x'}):
            with self.subTest(**kwargs):
                with self.assertRaises(IntentError):
                    Intent(**kwargs)

    def test_la_dificultad_por_defecto_es_media(self):
        self.assertEqual(validate_intent({'action': 'skill_check', 'skill': 'buscar'}).difficulty, 15)
        out = resolve_intent(FixedDice([5, 5]), hero(initiative=None), [], Intent('skill_check', skill='buscar'))
        self.assertEqual(out.events[0]['difficulty'], 15)

    def test_el_interprete_no_puede_proponer_estabilizarse(self):
        with self.assertRaises(IntentError):
            validate_intent({'action': 'stabilize'})


class RulesetOwnsTheNumbersTests(unittest.TestCase):
    """E7: cada número de las reglas sale del reglamento que se pasa, no de uno fijo."""

    def test_la_dificultad_normal_es_la_del_reglamento(self):
        easy = Ruleset(default_difficulty=10)
        self.assertEqual(validate_intent({'action': 'skill_check', 'skill': 'buscar'}, easy).difficulty, 10)
        out = resolve_intent(FixedDice([5, 5]), hero(initiative=None), [], Intent('skill_check', skill='buscar'), easy)
        self.assertEqual(out.events[0]['difficulty'], 10)

    def test_la_tirada_de_atributos(self):
        three_d6 = Ruleset(attribute_dice=DiceSpec(3, 6), attribute_dice_kept=3)
        r = roll_attribute(FixedDice([2, 6, 3]), three_d6)
        self.assertEqual((r.value, r.dropped), (11, ()))
        with self.assertRaises(ValueError):
            Ruleset(attribute_dice=DiceSpec(4, 6), attribute_dice_kept=5)

    def test_los_pv_minimos_al_subir_de_nivel(self):
        generous = Ruleset(min_hp_per_level=3)
        weak = HeroProgress(level=1, xp=0, hp=10, max_hp=10)
        self.assertEqual(grant_xp(FixedDice([1]), weak, 10, fue_bonus=-2).level_ups[0].hp_gained, 1)
        self.assertEqual(grant_xp(FixedDice([1]), weak, 10, fue_bonus=-2, rules=generous).level_ups[0].hp_gained, 3)

    def test_estabilizarse(self):
        harsh = Ruleset(stabilized_hp=3, bleed_per_failure=2)
        self.assertEqual(resolve_intent(FixedDice([5, 5]), hero(hp=-6), [], Intent('stabilize'), harsh).hero.hp, 3)
        self.assertEqual(resolve_intent(FixedDice([4, 5]), hero(hp=-3), [], Intent('stabilize'), harsh).hero.hp, -5)


class ResolveOnlyEngineErrorsTests(unittest.TestCase):
    """M2, M3: tabla explícita de acciones y solo errores del motor."""

    def test_algo_que_no_es_una_intencion_validada_es_un_error_del_motor(self):
        with self.assertRaises(EngineError):
            resolve_intent(FixedDice([]), hero(), [wolf()], {'action': 'attack', 'target_id': 'lobo_1'})

    def test_una_accion_sin_resolver_se_rechaza_y_no_se_convierte_en_ataque(self):
        handlers = {k: v for k, v in actions._HANDLERS.items() if k != 'rest'}
        with mock.patch.object(actions, '_HANDLERS', handlers):
            with self.assertRaises(ActionError) as ctx:
                resolve_intent(FixedDice([]), hero(), [], Intent('rest'))
        self.assertEqual(ctx.exception.code, 'unknown_action')


class ManaTests(unittest.TestCase):
    """M1, M5."""

    def test_subir_de_nivel_aumenta_el_mana_maximo_y_el_actual(self):
        mage = hero(class_key='mago', attrs=Attributes(10, 12, 16), xp=9, mp=10, max_mp=19)
        # 10+9 natural = crítico (lobo con 1 PV cae); 1d6 = 3 de PV al subir.
        outcome = resolve_intent(FixedDice([10, 9, 3]), mage, [wolf(hp=1)], Intent('attack', target_id='lobo_1'))
        self.assertEqual(outcome.hero.level, 2)
        self.assertEqual(outcome.max_mp, 22)  # MEN 16 + 3 × 2
        self.assertEqual(outcome.mp, 13)      # sube lo mismo que el máximo

    def test_solo_los_lanzadores_tienen_mana_y_nunca_negativo(self):
        self.assertEqual(hero_max_mana('guerrero', Attributes(10, 10, 18), 5), 0)
        self.assertEqual(hero_max_mana('mago', Attributes(10, 10, 9), 10), 0)  # 9 − 1 × 10 = −1
        self.assertEqual(hero_max_mana('clerigo', Attributes(10, 10, 14), 1), 16)


class FoeDefeatTests(unittest.TestCase):
    """M4: un enemigo ya caído no es una nueva victoria."""

    def test_atacar_a_un_enemigo_caido_se_rechaza_sin_dar_px(self):
        m = wolf()
        fallen = FoeState('lobo_1', Combatant('Lobo', -3, 13, 14, 3, m.combatant.damage), 3, initiative=1)
        with self.assertRaises(ActionError) as ctx:
            resolve_intent(FixedDice([10, 10]), hero(), [fallen], Intent('attack', target_id='lobo_1'))
        self.assertEqual(ctx.exception.code, 'target_down')

    def test_los_monstruos_mueren_a_0_por_regla_del_motor(self):
        foe = FoeState.monster('lobo_1', name='Lobo', hp=0, max_hp=13, armor_class=14, attack_bonus=3,
                               damage=DiceSpec(1, 6, 1), xp_reward=3)
        self.assertTrue(foe.combatant.is_dead)


class HpFloorTests(unittest.TestCase):
    """M6: el registro y la base de datos coinciden."""

    def test_los_pv_del_heroe_no_bajan_de_menos_10(self):
        # El héroe falla (1+1), el ogro impacta (10+8) y hace 3d10+20 = 50.
        outcome = resolve_intent(FixedDice([1, 1, 10, 8, 10, 10, 10]), hero(hp=1), [brute()],
                                 Intent('attack', target_id='ogro_1'))
        self.assertEqual(outcome.hero.hp, HERO_DIES_AT)
        self.assertEqual(outcome.events[1]['target_hp_after'], HERO_DIES_AT)
        self.assertEqual(outcome.events[-1]['type'], 'hero_dead')

    def test_los_pv_del_monstruo_no_bajan_de_0(self):
        outcome = resolve_intent(FixedDice([10, 9]), hero(), [wolf(hp=2)], Intent('attack', target_id='lobo_1'))
        self.assertEqual(outcome.foes[0].combatant.hp, 0)
        self.assertEqual(outcome.events[0]['target_hp_after'], 0)


class XpTests(unittest.TestCase):
    """M7."""

    def test_un_progreso_incoherente_no_sube_de_nivel_gratis(self):
        with self.assertRaises(ValueError):
            grant_xp(FixedDice([3]), HeroProgress(level=1, xp=15, hp=10, max_hp=10), 0, fue_bonus=0)

    def test_en_el_nivel_maximo_no_se_anuncian_px_que_no_se_aplican(self):
        veteran = hero(level=20, xp=0)
        outcome = resolve_intent(FixedDice([10, 9]), veteran, [wolf(hp=1)], Intent('attack', target_id='lobo_1'))
        self.assertIn('foe_defeated', [e['type'] for e in outcome.events])
        self.assertNotIn('xp', [e['type'] for e in outcome.events])
        self.assertEqual(grant_xp(FixedDice([]), veteran.progress, 3, fue_bonus=0).xp_gained, 0)


class ImmutabilityTests(unittest.TestCase):
    """M7, M8: estados y reglas validados y de solo lectura."""

    def test_las_habilidades_del_estado_no_se_pueden_cambiar_ni_desde_fuera(self):
        levels = {'sigilo': 2}
        state = hero(skills=levels)
        levels['sigilo'] = 9
        self.assertEqual(state.skills['sigilo'], 2)
        with self.assertRaises(TypeError):
            state.skills['sigilo'] = 5

    def test_los_bonos_de_clase_del_catalogo_son_de_solo_lectura(self):
        cls = next(c for c in CLASSES.values() if c.skill_bonuses)
        with self.assertRaises(TypeError):
            cls.skill_bonuses['buscar'] = 99

    def test_el_estado_del_heroe_se_valida(self):
        for kwargs in ({'mp': 5, 'max_mp': 3}, {'level': 0}, {'xp': -1}, {'skills': {'sigilo': -1}}):
            with self.subTest(**kwargs):
                with self.assertRaises(ValueError):
                    hero(**kwargs)

    def test_el_reglamento_se_valida(self):
        for kwargs in ({'xp_per_level': 0}, {'max_level': 0}, {'crit_min': 25}, {'crit_min': 1}):
            with self.subTest(**kwargs):
                with self.assertRaises(ValueError):
                    Ruleset(**kwargs)
