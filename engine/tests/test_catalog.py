import unittest

from engine.catalog import STARTER_KITS, ARMORS, ATTRIBUTE_KEYS, CLASSES, RACES, SHIELDS, SKILLS, WEAPONS
from engine.character import armor_class, equipped_armor_class, validate_equipment
from engine.character import Attributes


class CatalogTests(unittest.TestCase):
    def test_tamanos(self):
        self.assertEqual(
            (len(SKILLS), len(RACES), len(CLASSES), len(WEAPONS), len(ARMORS), len(SHIELDS)),
            (24, 6, 5, 16, 4, 3),
        )

    def test_habilidades_usan_des_o_men(self):
        for skill in SKILLS.values():
            self.assertIn(skill.attribute, ('des', 'men'))
            self.assertIn(skill.attribute, ATTRIBUTE_KEYS)

    def test_las_claves_coinciden_con_los_diccionarios(self):
        for table in (SKILLS, RACES, CLASSES, WEAPONS, ARMORS, SHIELDS):
            for key, item in table.items():
                self.assertEqual(key, item.key)

    def test_bonos_de_clase_apuntan_a_habilidades_reales(self):
        for cls in CLASSES.values():
            for skill in cls.skill_bonuses:
                self.assertIn(skill, SKILLS)

    def test_restricciones_de_armadura(self):
        self.assertEqual(CLASSES['mago'].armors, {'tela'})
        self.assertNotIn('placas', CLASSES['clerigo'].armors)
        self.assertEqual(CLASSES['guerrero'].armors, set(ARMORS))

    def test_orden_de_atributos_es_una_permutacion(self):
        for cls in CLASSES.values():
            self.assertEqual(sorted(cls.attribute_order), sorted(ATTRIBUTE_KEYS))

    def test_solo_los_lanzadores_tienen_magia(self):
        self.assertEqual({k for k, c in CLASSES.items() if c.spellcasting}, {'mago', 'clerigo'})

    def test_ca_malla_y_escudo_mediano_con_bono_de_des_1(self):
        # 10 + 1 (DES) + 5 (malla) + 2 (escudo mediano) = 18
        ca = armor_class(1, ARMORS['malla'].ac_bonus, SHIELDS['mediano'].ac_bonus)
        self.assertEqual(ca, 18)

    def test_las_armas_a_distancia_no_son_a_dos_manos_ni_ligeras(self):
        for weapon in WEAPONS.values():
            if weapon.ranged:
                self.assertFalse(weapon.light)


    def test_cada_clase_tiene_un_kit_inicial_legal(self):
        self.assertEqual(set(STARTER_KITS), set(CLASSES))
        for key, kit in STARTER_KITS.items():
            with self.subTest(clase=key):
                validate_equipment(key, kit.armor, kit.shield, kit.weapon)

    def test_kit_de_guerrero_da_ca_18_con_des_12(self):
        kit = STARTER_KITS['guerrero']
        self.assertEqual(equipped_armor_class(Attributes(10, 12, 10), kit.armor, kit.shield), 18)


if __name__ == '__main__':
    unittest.main()
