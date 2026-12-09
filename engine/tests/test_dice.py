import random
import unittest

from engine.dice import DiceError, DiceRoll, DiceSpec, FixedDice, RandomDice


class DiceSpecTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(DiceSpec.parse('2d10+3'), DiceSpec(2, 10, 3))
        self.assertEqual(DiceSpec.parse(' 1D6 - 1 '), DiceSpec(1, 6, -1))
        self.assertEqual(DiceSpec.parse('3d8'), DiceSpec(3, 8, 0))

    def test_parse_invalido(self):
        for text in ('', 'd6', '2d', '2x6', '0d6', '1d1', '101d6', '1d6+', '1d6+2+3'):
            with self.subTest(text=text), self.assertRaises(DiceError):
                DiceSpec.parse(text)

    def test_str_y_rango(self):
        spec = DiceSpec(2, 10, 3)
        self.assertEqual(str(spec), '2d10+3')
        self.assertEqual(str(DiceSpec(1, 6)), '1d6')
        self.assertEqual((spec.minimum, spec.maximum), (5, 23))


class DiceRollTests(unittest.TestCase):
    def test_total_y_descripcion(self):
        roll = DiceRoll(DiceSpec(2, 10, 3), (4, 7))
        self.assertEqual(roll.total, 14)
        self.assertEqual(roll.describe(), '2d10 (4+7) +3 = 14')

    def test_rechaza_valores_imposibles(self):
        with self.assertRaises(DiceError):
            DiceRoll(DiceSpec(1, 6), (7,))
        with self.assertRaises(DiceError):
            DiceRoll(DiceSpec(1, 6), (0,))
        with self.assertRaises(DiceError):
            DiceRoll(DiceSpec(2, 6), (3,))


class RollerTests(unittest.TestCase):
    def test_fixed_dice_entrega_en_orden_y_se_agota(self):
        dice = FixedDice([1, 2, 3])
        self.assertEqual(dice.roll(DiceSpec(2, 6)).rolls, (1, 2))
        self.assertEqual(dice.remaining, 1)
        with self.assertRaises(DiceError):
            dice.roll(DiceSpec(2, 6))

    def test_fixed_dice_valida_el_rango(self):
        with self.assertRaises(DiceError):
            FixedDice([11]).roll(DiceSpec(1, 10))

    def test_random_dice_reproducible_con_semilla(self):
        spec = DiceSpec(5, 10)
        a = RandomDice(random.Random(42)).roll(spec)
        b = RandomDice(random.Random(42)).roll(spec)
        self.assertEqual(a, b)

    def test_random_dice_siempre_en_rango(self):
        dice = RandomDice(random.Random(1))
        for _ in range(500):
            self.assertTrue(all(1 <= v <= 6 for v in dice.roll(DiceSpec(3, 6)).rolls))
