import unittest

from engine.dice import DiceSpec, FixedDice
from engine.rules import (
    AE_RULESET, Difficulty, actions_per_turn, grant_xp, resolve_attack, resolve_check,
    resolve_combat_round, roll_initiative, xp_to_next_level,
)
from engine.state import Combatant, HeroProgress


def hero(hp=20, **kw):
    base = dict(name='Aria', hp=hp, max_hp=20, armor_class=15, attack_bonus=3,
                damage=DiceSpec(1, 8, 2))
    base.update(kw)
    return Combatant(**base)


def wolf(hp=13, **kw):
    base = dict(name='Lobo', hp=hp, max_hp=13, armor_class=14, attack_bonus=3,
                damage=DiceSpec(1, 6, 1), dies_at=0)
    base.update(kw)
    return Combatant(**base)


class CheckTests(unittest.TestCase):
    def test_exito_exacto_en_la_dificultad(self):
        r = resolve_check(FixedDice([5, 6]), bonus=4, difficulty=Difficulty.MEDIUM)
        self.assertEqual(r.total, 15)
        self.assertTrue(r.success)
        self.assertEqual(r.margin, 0)

    def test_fallo_por_uno(self):
        r = resolve_check(FixedDice([5, 5]), bonus=4, difficulty=15)
        self.assertEqual(r.total, 14)
        self.assertFalse(r.success)
        self.assertEqual(r.margin, -1)

    def test_dificultades_del_manual(self):
        self.assertEqual([int(d) for d in Difficulty], [10, 15, 20])

    def test_iniciativa_es_2d10_mas_des(self):
        self.assertEqual(roll_initiative(FixedDice([3, 4]), 2).total, 9)


class AttackTests(unittest.TestCase):
    def test_impacto_y_dano(self):
        dice = FixedDice([6, 5, 4])  # 2d10=11+3=14 >= CA 14; daño 1d8=4+2
        r = resolve_attack(dice, hero(), wolf())
        self.assertTrue(r.hit)
        self.assertFalse(r.critical)
        self.assertEqual(r.damage, 6)
        self.assertEqual(r.target_after.hp, 7)
        self.assertEqual(dice.remaining, 0)

    def test_fallo_no_tira_dano(self):
        dice = FixedDice([4, 6])  # 10+3=13 < 14
        r = resolve_attack(dice, hero(), wolf())
        self.assertFalse(r.hit)
        self.assertIsNone(r.damage_roll)
        self.assertEqual(r.target_after.hp, 13)

    def test_critico_con_19_natural_impacta_siempre_y_dano_maximo(self):
        dice = FixedDice([9, 10])  # suma natural 19
        r = resolve_attack(dice, hero(attack_bonus=-5), wolf(armor_class=30))
        self.assertTrue(r.critical)
        self.assertTrue(r.hit)
        self.assertEqual(r.damage, 10)  # 8 + 2
        self.assertIsNone(r.damage_roll)
        self.assertEqual(dice.remaining, 0)

    def test_18_natural_no_es_critico(self):
        r = resolve_attack(FixedDice([9, 9]), hero(attack_bonus=-5), wolf(armor_class=30))
        self.assertFalse(r.critical)
        self.assertFalse(r.hit)

    def test_el_bono_no_cuenta_para_el_critico(self):
        # natural 15 + bono 10 = 25, pero no es crítico
        r = resolve_attack(FixedDice([7, 8, 1]), hero(attack_bonus=10), wolf())
        self.assertFalse(r.critical)

    def test_el_personaje_baja_a_pv_negativos_sin_morir(self):
        r = resolve_attack(FixedDice([10, 10]), wolf(), hero(hp=3))  # crítico: 6+1=7
        self.assertEqual(r.target_after.hp, -4)
        self.assertTrue(r.target_down)
        self.assertFalse(r.target_dead)

    def test_el_personaje_muere_a_menos_10(self):
        r = resolve_attack(FixedDice([10, 10]), wolf(), hero(hp=-5))  # 7 -> -12
        self.assertTrue(r.target_dead)

    def test_el_monstruo_muere_a_0(self):
        r = resolve_attack(FixedDice([10, 10]), hero(), wolf(hp=5))
        self.assertTrue(r.target_dead)

    def test_no_ataca_quien_esta_fuera_de_combate(self):
        with self.assertRaises(ValueError):
            resolve_attack(FixedDice([1, 1]), hero(hp=0), wolf())

    def test_no_se_ataca_a_un_muerto(self):
        with self.assertRaises(ValueError):
            resolve_attack(FixedDice([1, 1]), hero(), wolf(hp=0))


class CombatRoundTests(unittest.TestCase):
    def test_victoria_sin_represalia(self):
        r = resolve_combat_round(FixedDice([10, 10]), hero(), wolf(hp=5))
        self.assertIsNone(r.enemy_attack)
        self.assertEqual(r.outcome, 'victory')

    def test_el_enemigo_contraataca(self):
        # héroe falla (10+3=13 < 14); lobo impacta (16+3=19 >= 15) y hace 1d6+1 = 3+1
        dice = FixedDice([4, 6, 8, 8, 3])
        r = resolve_combat_round(dice, hero(), wolf())
        self.assertFalse(r.player_attack.hit)
        self.assertTrue(r.enemy_attack.hit)
        self.assertEqual(r.player_after.hp, 20 - 4)
        self.assertEqual(r.outcome, 'ongoing')

    def test_derrota(self):
        r = resolve_combat_round(FixedDice([1, 1, 10, 10]), hero(hp=2), wolf())
        self.assertEqual(r.outcome, 'defeat')


class ProgressTests(unittest.TestCase):
    def test_px_necesarios(self):
        self.assertEqual([xp_to_next_level(n) for n in (1, 2, 20)], [10, 20, 200])

    def test_sin_subir(self):
        r = grant_xp(FixedDice([]), HeroProgress(1, 0, 10, 10), 9, fue_bonus=1)
        self.assertEqual(r.after.xp, 9)
        self.assertEqual(r.level_ups, ())

    def test_sube_de_nivel_y_arrastra_el_sobrante(self):
        r = grant_xp(FixedDice([4]), HeroProgress(1, 5, 8, 12), 7, fue_bonus=2)
        self.assertEqual(r.after.level, 2)
        self.assertEqual(r.after.xp, 2)
        self.assertEqual(r.after.max_hp, 18)
        self.assertEqual(r.after.hp, 14)  # no cura por completo
        lu = r.level_ups[0]
        self.assertEqual((lu.hp_gained, lu.attribute_points, lu.skill_points), (6, 0, 4))
        self.assertEqual(lu.hp_roll.rolls, (4,))

    def test_punto_de_atributo_en_nivel_multiplo_de_3(self):
        r = grant_xp(FixedDice([3]), HeroProgress(2, 0, 10, 10), 20, fue_bonus=0)
        self.assertEqual(r.after.level, 3)
        self.assertEqual(r.level_ups[0].attribute_points, 1)

    def test_varias_subidas_de_un_golpe(self):
        r = grant_xp(FixedDice([1, 1]), HeroProgress(1, 0, 10, 10), 30, fue_bonus=0)
        self.assertEqual(r.after.level, 3)
        self.assertEqual(len(r.level_ups), 2)
        self.assertEqual(r.after.xp, 0)

    def test_minimo_un_pv_por_nivel(self):
        r = grant_xp(FixedDice([1]), HeroProgress(1, 0, 10, 10), 10, fue_bonus=-4)
        self.assertEqual(r.level_ups[0].hp_gained, 1)

    def test_nivel_maximo(self):
        r = grant_xp(FixedDice([]), HeroProgress(20, 0, 50, 50), 500, fue_bonus=3)
        self.assertEqual(r.after.level, AE_RULESET.max_level)
        self.assertEqual(r.after.xp, 0)
        self.assertEqual(r.level_ups, ())

    def test_se_detiene_en_nivel_20(self):
        r = grant_xp(FixedDice([1]), HeroProgress(19, 0, 50, 50), 10_000, fue_bonus=0)
        self.assertEqual(r.after.level, 20)
        self.assertEqual(r.after.xp, 0)

    def test_px_negativos_rechazados(self):
        with self.assertRaises(ValueError):
            grant_xp(FixedDice([]), HeroProgress(1, 0, 10, 10), -1, fue_bonus=0)

    def test_acciones_por_turno(self):
        self.assertEqual([actions_per_turn(n) for n in (1, 4, 5, 10, 15, 20)], [1, 1, 2, 3, 4, 5])


class StateTests(unittest.TestCase):
    def test_validaciones(self):
        with self.assertRaises(ValueError):
            hero(hp=21)
        with self.assertRaises(ValueError):
            hero(max_hp=0, hp=0)
        with self.assertRaises(ValueError):
            hero(dies_at=1)

    def test_pv_negativos_permitidos(self):
        self.assertTrue(hero(hp=-10).is_dead)
        self.assertFalse(hero(hp=-9).is_dead)
        self.assertTrue(hero(hp=0).is_down)


if __name__ == '__main__':
    unittest.main()
