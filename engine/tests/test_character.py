import unittest

from engine.catalog import WEAPONS
from engine.character import (
    Attributes,
    apply_race,
    armor_class,
    assign_attributes,
    attack_profile,
    attribute_bonus,
    equipped_armor_class,
    initial_hp,
    max_mana,
    max_spell_level,
    roll_attribute,
    roll_attribute_set,
    skill_bonus,
    spell_mana_cost,
    spell_save_dc,
    spend_skill_points,
    touch_armor_class,
    validate_equipment,
)
from engine.dice import DiceSpec, FixedDice

A = Attributes(10, 10, 10)


class AttributeTests(unittest.TestCase):
    def test_tabla_de_bonos(self):
        esperado = {3: -4, 4: -3, 5: -3, 6: -2, 8: -1, 9: -1, 10: 0, 11: 0, 12: 1, 14: 2,
                    15: 2, 16: 3, 18: 4, 20: 5, 21: 5}
        for valor, bono in esperado.items():
            with self.subTest(valor=valor):
                self.assertEqual(attribute_bonus(valor), bono)

    def test_4d6_descartando_el_menor(self):
        r = roll_attribute(FixedDice([2, 6, 3, 5]))
        self.assertEqual(r.dropped, (2,))
        self.assertEqual(sorted(r.kept), [3, 5, 6])
        self.assertEqual(r.value, 14)

    def test_tres_tiradas(self):
        tres = roll_attribute_set(FixedDice([1, 1, 1, 1, 6, 6, 6, 6, 3, 3, 3, 3]))
        self.assertEqual([t.value for t in tres], [3, 18, 9])

    def test_atributos_invalidos(self):
        with self.assertRaises(ValueError):
            Attributes(0, 10, 10)
        with self.assertRaises(ValueError):
            A.plus(sab=1)


class AssignTests(unittest.TestCase):
    def test_el_mayor_va_al_atributo_principal(self):
        self.assertEqual(assign_attributes((9, 16, 12), 'guerrero'), Attributes(16, 12, 9))
        self.assertEqual(assign_attributes((9, 16, 12), 'picaro'), Attributes(12, 16, 9))
        self.assertEqual(assign_attributes((9, 16, 12), 'mago'), Attributes(9, 12, 16))

    def test_valida_clase_y_cantidad(self):
        with self.assertRaises(ValueError):
            assign_attributes((9, 16, 12), 'bardo')
        with self.assertRaises(ValueError):
            assign_attributes((9, 16), 'mago')


class RaceTests(unittest.TestCase):
    def test_humano(self):
        self.assertEqual(apply_race(A, 'humano', ('fue', 'men')), Attributes(11, 10, 11))

    def test_humano_atributos_repetidos(self):
        with self.assertRaises(ValueError):
            apply_race(A, 'humano', ('fue', 'fue'))

    def test_elfo(self):
        self.assertEqual(apply_race(A, 'elfo', ('men',)), Attributes(10, 10, 12))
        self.assertEqual(apply_race(A, 'elfo', ('des',)), Attributes(10, 12, 10))
        with self.assertRaises(ValueError):
            apply_race(A, 'elfo', ('fue',))

    def test_semielfo(self):
        self.assertEqual(apply_race(A, 'semielfo', ('fue',)), Attributes(11, 11, 10))
        with self.assertRaises(ValueError):
            apply_race(A, 'semielfo', ('des',))

    def test_fijas(self):
        self.assertEqual(apply_race(A, 'enano'), Attributes(12, 10, 10))
        self.assertEqual(apply_race(A, 'mediano'), Attributes(10, 12, 10))
        self.assertEqual(apply_race(A, 'gnomo'), Attributes(10, 11, 11))
        with self.assertRaises(ValueError):
            apply_race(A, 'enano', ('fue',))

    def test_raza_desconocida(self):
        with self.assertRaises(ValueError):
            apply_race(A, 'dragon')


class DerivedTests(unittest.TestCase):
    def test_pv_iniciales(self):
        r = initial_hp(FixedDice([4]), 14)
        self.assertEqual(r.total, 18)
        self.assertEqual(initial_hp(FixedDice([]), 14, maximize=True).total, 20)

    def test_mana(self):
        self.assertEqual(max_mana(Attributes(10, 10, 15), 3), 21)

    def test_coste_de_hechizos(self):
        self.assertEqual([spell_mana_cost(n) for n in range(4)], [1, 3, 5, 7])
        self.assertEqual([spell_mana_cost(n, favorite=True) for n in (1, 2, 3)], [2, 4, 6])
        with self.assertRaises(ValueError):
            spell_mana_cost(0, favorite=True)

    def test_nivel_maximo_de_hechizo(self):
        self.assertEqual([max_spell_level(n) for n in (1, 2, 3, 4, 19, 20)], [1, 1, 2, 2, 10, 10])

    def test_cd_de_salvacion(self):
        self.assertEqual(spell_save_dc(Attributes(10, 10, 16), 4), 17)

    def test_clase_de_armadura(self):
        self.assertEqual(armor_class(2, 3, 2), 17)
        self.assertEqual(touch_armor_class(2), 12)


class AttackProfileTests(unittest.TestCase):
    def test_guerrero_espada_larga(self):
        p = attack_profile(Attributes(16, 10, 10), 1, 'guerrero', WEAPONS['espada_larga'])
        self.assertEqual(p.attack_bonus, 3 + 1 + 1)
        self.assertEqual(p.damage, DiceSpec(1, 10, 3 + 1))

    def test_guerrero_mandoble_dobla_fue(self):
        p = attack_profile(Attributes(16, 10, 10), 1, 'guerrero', WEAPONS['mandoble'])
        self.assertEqual(p.damage, DiceSpec(1, 12, 3 * 2 + 1))

    def test_guerrero_daga_usa_des_si_es_mejor_que_fue(self):
        p = attack_profile(Attributes(12, 16, 10), 1, 'guerrero', WEAPONS['daga'])
        self.assertEqual(p.attack_bonus, 3 + 1 + 1)      # DES +3, nivel, especial
        self.assertEqual(p.damage, DiceSpec(1, 6, 1))    # sin FUE al daño

    def test_guerrero_daga_con_mas_fue_usa_fue(self):
        # M13: con FUE 16 / DES 8 antes atacaba con DES (+1); ahora con FUE, como un mago.
        p = attack_profile(Attributes(16, 8, 10), 1, 'guerrero', WEAPONS['daga'])
        self.assertEqual(p.attack_bonus, 3 + 1 + 1)
        self.assertEqual(p.damage, DiceSpec(1, 6, 3 + 1))

    def test_mago_daga_usa_fue(self):
        p = attack_profile(Attributes(14, 16, 10), 1, 'mago', WEAPONS['daga'])
        self.assertEqual(p.attack_bonus, 2 + 1)
        self.assertEqual(p.damage, DiceSpec(1, 6, 2))

    def test_explorador_arco_largo_nivel_5(self):
        p = attack_profile(Attributes(10, 14, 10), 5, 'explorador', WEAPONS['arco_largo'])
        self.assertEqual(p.attack_bonus, 2 + 5)
        self.assertEqual(p.damage, DiceSpec(1, 8, 2))

    def test_picaro_a_dos_armas_sin_penalizacion(self):
        sola = attack_profile(A, 1, 'picaro', WEAPONS['daga'])
        doble = attack_profile(A, 1, 'picaro', WEAPONS['daga'], dual_wield=True)
        self.assertEqual(sola.attack_bonus, doble.attack_bonus)

    def test_guerrero_a_dos_armas_penaliza(self):
        sola = attack_profile(A, 1, 'guerrero', WEAPONS['espada_corta'])
        doble = attack_profile(A, 1, 'guerrero', WEAPONS['espada_corta'], dual_wield=True)
        self.assertEqual(doble.attack_bonus, sola.attack_bonus - 2)

    def test_mago_no_puede_dos_armas(self):
        with self.assertRaises(ValueError):
            attack_profile(A, 1, 'mago', WEAPONS['daga'], dual_wield=True)

    def test_dos_armas_exige_armas_ligeras(self):
        with self.assertRaises(ValueError):
            attack_profile(A, 1, 'guerrero', WEAPONS['espada_larga'], dual_wield=True)

    def test_clase_desconocida(self):
        with self.assertRaises(ValueError):
            attack_profile(A, 1, 'bardo', WEAPONS['daga'])


class SkillTests(unittest.TestCase):
    def test_bono_de_habilidad(self):
        attrs = Attributes(10, 14, 12)  # DES +2, MEN +1
        self.assertEqual(skill_bonus(attrs, 'guerrero', 'sigilo', {'sigilo': 3}), 5)
        self.assertEqual(skill_bonus(attrs, 'guerrero', 'ocultismo', {}), 1)
        self.assertEqual(skill_bonus(attrs, 'mago', 'ocultismo', {'ocultismo': 1}), 1 + 1 + 2)
        self.assertEqual(skill_bonus(attrs, 'picaro', 'trampas_cerraduras', {}), 2 + 2)

    def test_habilidad_o_clase_desconocida(self):
        with self.assertRaises(ValueError):
            skill_bonus(A, 'guerrero', 'volar', {})
        with self.assertRaises(ValueError):
            skill_bonus(A, 'bardo', 'sigilo', {})

    def test_repartir_puntos(self):
        nuevos, gastados = spend_skill_points({'sigilo': 1}, {'sigilo': 2, 'buscar': 1}, 4)
        self.assertEqual(nuevos, {'sigilo': 3, 'buscar': 1})
        self.assertEqual(gastados, 3)

    def test_no_muta_la_entrada_ni_guarda_ceros(self):
        original = {'sigilo': 1}
        nuevos, _ = spend_skill_points(original, {'buscar': 0}, 4)
        self.assertEqual(original, {'sigilo': 1})
        self.assertEqual(nuevos, {'sigilo': 1})

    def test_rechaza_exceso_negativos_y_desconocidas(self):
        for incs in ({'sigilo': 5}, {'sigilo': -1}, {'volar': 1}):
            with self.subTest(incs=incs), self.assertRaises(ValueError):
                spend_skill_points({}, incs, 4)


class EquipmentTests(unittest.TestCase):
    def test_equipo_valido(self):
        validate_equipment('guerrero', 'placas', 'grande', 'espada_larga')
        validate_equipment('mago', 'tela', None, 'baston')
        validate_equipment('picaro', None, None, None)

    def test_equipo_prohibido(self):
        casos = [('mago', 'cuero', None, None), ('clerigo', 'placas', None, None),
                 ('picaro', None, 'pequeno', None), ('explorador', None, 'grande', None),
                 ('guerrero', None, 'pequeno', 'mandoble'), ('guerrero', 'oro', None, None),
                 ('guerrero', None, 'escudo', None), ('guerrero', None, None, 'bazuca')]
        for caso in casos:
            with self.subTest(caso=caso), self.assertRaises(ValueError):
                validate_equipment(*caso)

    def test_ca_con_equipo(self):
        self.assertEqual(equipped_armor_class(Attributes(10, 12, 10), 'malla', 'mediano'), 18)
        self.assertEqual(equipped_armor_class(Attributes(10, 12, 10), None, None), 11)


if __name__ == '__main__':
    unittest.main()
