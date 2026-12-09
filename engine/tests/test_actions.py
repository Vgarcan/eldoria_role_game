import unittest

from engine.actions import ActionError, Intent, IntentError, resolve_intent, validate_intent
from engine.bestiary import MONSTERS
from engine.character import Attributes, Loadout
from engine.dice import FixedDice
from engine.rules import AE_RULESET
from engine.state import FoeState, HeroState

# Con FUE 14 y DES 12, un guerrero de nivel 1 con este equipo tiene CA 15, ataque +4 y daño 1d8+3.
LOADOUT = Loadout('cuero', 'pequeno', 'hacha_1_mano')


def hero(hp=20, mp=0, max_mp=0, **kw):
    """Héroe de prueba. Por defecto el combate ya ha empezado y va primero en la iniciativa,
    para que cada prueba solo lleve los dados de su ronda (initiative=None: combate nuevo)."""
    attrs = Attributes(14, 12, 10)  # FUE +2, DES +1, MEN 0
    base = dict(
        name='Aria', class_key='guerrero', level=1, xp=0, attrs=attrs, skills={'sigilo': 2},
        hp=hp, max_hp=20, loadout=LOADOUT, mp=mp, max_mp=max_mp, initiative=20,
    )
    base.update(kw)
    return HeroState(**base)


def wolf(ref='lobo_1', hp=13, initiative=1):
    """Lobo del bestiario. Por defecto ya tiene iniciativa (más baja que la del héroe)."""
    m = MONSTERS['lobo']
    return FoeState.monster(ref, name=m.name, hp=hp, max_hp=m.hp, armor_class=m.armor_class,
                            attack_bonus=m.attack_bonus, damage=m.damage, xp_reward=m.xp_reward,
                            initiative=initiative)


class IntentSchemaTests(unittest.TestCase):
    def test_intenciones_validas(self):
        self.assertEqual(validate_intent({'action': 'converse'}), Intent('converse'))
        self.assertEqual(validate_intent({'action': 'rest'}), Intent('rest'))
        self.assertEqual(
            validate_intent({'action': 'skill_check', 'skill': 'sigilo'}),
            Intent('skill_check', skill='sigilo', difficulty=15),
        )
        self.assertEqual(validate_intent({'action': 'attack', 'target_id': ' lobo_1 '}).target_id, 'lobo_1')
        intent = validate_intent({'action': 'clarify', 'clarification': '¿A quién?'})
        self.assertEqual(intent.clarification, '¿A quién?')

    def test_los_nulos_cuentan_como_ausentes(self):
        i = validate_intent({'action': 'converse', 'skill': None, 'target_id': None})
        self.assertEqual(i, Intent('converse'))

    def test_rechazos(self):
        malos = [
            'texto', None, [], {}, {'action': 'volar'}, {'action': 'stabilize'}, {'action': 'rest', 'target_id': 'x'},
            {'action': 'converse', 'hp': 999},
            {'action': 'converse', 'skill': 'sigilo'},
            {'action': 'skill_check'}, {'action': 'skill_check', 'skill': 'volar'},
            {'action': 'skill_check', 'skill': 'sigilo', 'difficulty': 12},
            {'action': 'skill_check', 'skill': 'sigilo', 'difficulty': True},
            {'action': 'skill_check', 'skill': 'sigilo', 'difficulty': '15'},
            {'action': 'attack'}, {'action': 'attack', 'target_id': ''},
            {'action': 'attack', 'target_id': 5}, {'action': 'attack', 'target_id': 'x' * 41},
            {'action': 'attack', 'target_id': 'lobo_1', 'skill': 'sigilo'},
            {'action': 'clarify'}, {'action': 'clarify', 'clarification': 'x' * 201},
        ]
        for raw in malos:
            with self.subTest(raw=raw), self.assertRaises(IntentError):
                validate_intent(raw)

    def test_el_modelo_no_puede_colar_cambios_de_estado(self):
        for campo in ('hp', 'xp', 'reward', 'damage', 'sql'):
            with self.assertRaises(IntentError):
                validate_intent({'action': 'attack', 'target_id': 'lobo_1', campo: 5})


class ResolveTests(unittest.TestCase):
    def test_conversar_no_cambia_nada(self):
        out = resolve_intent(FixedDice([]), hero(), [wolf()], Intent('converse'))
        self.assertFalse(out.state_changed)
        self.assertEqual(out.events, ())

    def test_prueba_de_habilidad_usa_el_bono_completo(self):
        # sigilo: nivel 2 + DES +1 = 3 ; 2d10 = 5+6 -> 14 < 15
        out = resolve_intent(FixedDice([5, 6]), hero(), [], Intent('skill_check', skill='sigilo', difficulty=15))
        ev = out.events[0]
        self.assertEqual((ev['bonus'], ev['roll']['total'], ev['success'], ev['margin']), (3, 14, False, -1))
        self.assertTrue(out.state_changed)  # pasa el tiempo
        self.assertEqual(out.elapsed_seconds, AE_RULESET.skill_check_seconds)

    def test_ataque_con_impacto_y_contraataque(self):
        # héroe: 2d10=7+4... [6,5]=11+4=15>=14 impacta, daño 1d8=4+3=7 -> lobo 6
        # lobo: [3,3]=6+3=9 < 15 falla
        out = resolve_intent(FixedDice([6, 5, 4, 3, 3]), hero(), [wolf()], Intent('attack', target_id='lobo_1'))
        self.assertTrue(out.state_changed)
        self.assertEqual(out.foes[0].combatant.hp, 6)
        self.assertEqual(out.hero.hp, 20)
        self.assertEqual([e['type'] for e in out.events], ['attack', 'attack'])
        self.assertEqual(out.defeated, ())

    def test_victoria_da_px_y_sube_de_nivel(self):
        # crítico [10,10]: daño máx 8+3=11 -> lobo 2... usamos lobo con 5 PV
        # xp 3 de 10 necesarios; héroe con 8 xp -> sube a nivel 2; 1d6=4 + FUE +2 = 6 PV
        h = hero(xp=8)
        out = resolve_intent(FixedDice([10, 10, 4]), h, [wolf(hp=5)], Intent('attack', target_id='lobo_1'))
        self.assertEqual(out.defeated, ('lobo_1',))
        self.assertEqual((out.hero.level, out.hero.xp), (2, 1))
        self.assertEqual((out.hero.max_hp, out.hero.hp), (26, 26))
        self.assertEqual(out.level_ups[0].skill_points, 4)
        tipos = [e['type'] for e in out.events]
        self.assertEqual(tipos, ['attack', 'foe_defeated', 'xp', 'level_up'])

    def test_derrota_del_heroe(self):
        # héroe falla [1,1]; lobo crítico [10,10] = 7 daño máx; héroe con 5 -> -2
        out = resolve_intent(FixedDice([1, 1, 10, 10]), hero(hp=5), [wolf()], Intent('attack', target_id='lobo_1'))
        self.assertEqual(out.hero.hp, -2)
        self.assertEqual(out.events[-1]['type'], 'hero_down')

    def test_con_1_pv_un_critico_del_lobo_lo_deja_caido_pero_vivo(self):
        out = resolve_intent(FixedDice([1, 1, 10, 10]), hero(hp=1), [wolf()], Intent('attack', target_id='lobo_1'))
        self.assertEqual(out.hero.hp, -6)  # 1 - (6+1) de daño máximo
        self.assertEqual(out.events[-1]['type'], 'hero_down')  # no llega a -10

    def test_objetivo_inexistente(self):
        with self.assertRaises(ActionError):
            resolve_intent(FixedDice([]), hero(), [wolf()], Intent('attack', target_id='dragon_1'))

    def test_el_heroe_caido_solo_puede_estabilizarse(self):
        caido = hero(hp=0)
        for intent in (Intent('converse'), Intent('skill_check', skill='sigilo', difficulty=10),
                       Intent('attack', target_id='lobo_1'), Intent('rest')):
            with self.subTest(intent=intent), self.assertRaises(ActionError):
                resolve_intent(FixedDice([1] * 6), caido, [wolf()], intent)

    def test_el_heroe_muerto_no_hace_nada(self):
        muerto = hero(hp=-10)
        for intent in (Intent('converse'), Intent('stabilize')):
            with self.subTest(intent=intent), self.assertRaises(ActionError):
                resolve_intent(FixedDice([1] * 6), muerto, [], intent)

    def test_no_se_estabiliza_quien_no_esta_moribundo(self):
        with self.assertRaises(ActionError):
            resolve_intent(FixedDice([1, 1]), hero(), [], Intent('stabilize'))

    def test_estabilizar_con_exito_recobra_el_sentido_con_1_pv(self):
        # sanacion_hierbas: nivel 0 + MEN 0 = 0 ; 2d10 = 5+5 = 10 >= 10
        out = resolve_intent(FixedDice([5, 5]), hero(hp=-6), [wolf()], Intent('stabilize'))
        self.assertEqual(out.hero.hp, 1)
        self.assertTrue(out.state_changed)
        ev = out.events[0]
        self.assertEqual((ev['type'], ev['difficulty'], ev['roll']['total']),
                         ('stabilized', AE_RULESET.stabilize_dc, 10))

    def test_estabilizar_usa_el_bono_de_sanacion(self):
        # nivel de Sanación 3: 2d10 = 3+4 = 7 + 3 = 10 -> éxito
        h = hero(hp=-2, skills={'sanacion_hierbas': 3})
        out = resolve_intent(FixedDice([3, 4]), h, [], Intent('stabilize'))
        self.assertEqual(out.events[0]['type'], 'stabilized')

    def test_fallar_la_estabilizacion_cuesta_1_pv(self):
        out = resolve_intent(FixedDice([4, 5]), hero(hp=-3), [], Intent('stabilize'))  # 9 < 10
        self.assertEqual(out.hero.hp, -4)
        self.assertEqual([e['type'] for e in out.events], ['bleeding'])

    def test_se_muere_al_llegar_a_menos_10(self):
        out = resolve_intent(FixedDice([1, 1]), hero(hp=-9), [], Intent('stabilize'))
        self.assertEqual(out.hero.hp, -10)
        self.assertEqual([e['type'] for e in out.events], ['bleeding', 'hero_dead'])

    def test_descansar_recupera_pv_y_mana(self):
        h = hero(hp=4, mp=2, max_mp=9)
        out = resolve_intent(FixedDice([]), h, [], Intent('rest'))
        self.assertEqual((out.hero.hp, out.mp), (20, 9))
        self.assertEqual(out.events[0], {'type': 'rest', 'hp_restored': 16, 'mp_restored': 7})
        self.assertTrue(out.state_changed)

    def test_no_se_descansa_con_enemigos(self):
        with self.assertRaises(ActionError):
            resolve_intent(FixedDice([]), hero(hp=4), [wolf()], Intent('rest'))

    def test_no_se_descansa_si_ya_esta_al_maximo(self):
        with self.assertRaises(ActionError):
            resolve_intent(FixedDice([]), hero(), [], Intent('rest'))

    def test_los_otros_enemigos_no_cambian(self):
        a, b = wolf('lobo_1'), wolf('lobo_2')
        # Todos fallan: el héroe y los dos lobos (que ahora también atacan).
        out = resolve_intent(FixedDice([1, 1] * 3), hero(), [a, b], Intent('attack', target_id='lobo_1'))
        self.assertEqual(out.foes[1], b)

    def test_los_eventos_son_serializables(self):
        import json
        out = resolve_intent(FixedDice([10, 10, 4]), hero(xp=8), [wolf(hp=5)], Intent('attack', target_id='lobo_1'))
        json.dumps(out.events)


if __name__ == '__main__':
    unittest.main()
