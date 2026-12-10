"""Acciones del mundo: moverse, comprar, vender, equiparse y quitarse equipo. También el dinero."""
import unittest
from dataclasses import replace

from engine.actions import (
    WORLD_ACTIONS,
    ActionError,
    Intent,
    IntentError,
    StateError,
    check_state,
    resolve_intent,
    validate_intent,
)
from engine.catalog import CLASSES, COMMON_PACK, STARTER_KITS, STARTER_PACKS
from engine.character import Attributes, Loadout
from engine.dice import FixedDice
from engine.economy import buy_price, coins, gold, sell_price, silver, starting_money
from engine.ruleset import AE_RULESET, Ruleset
from engine.state import Carried, Exit, HeroState, ItemSpec, Offer, Surroundings, loadout_of
from engine.tests.test_actions import wolf

SWORD = ItemSpec('weapon', gold(15), 'espada_larga')
GREATSWORD = ItemSpec('weapon', gold(50), 'mandoble')
MAIL = ItemSpec('armor', gold(100), 'malla')
SHIELD = ItemSpec('shield', gold(20), 'mediano')
ROPE = ItemSpec('gear', gold(1))
TORCH = ItemSpec('gear', 1)


def hero(**kw):
    """Guerrero fuera de combate con espada larga, malla y escudo mediano puestos y 10 mo."""
    base = dict(
        name='Aria', class_key='guerrero', level=1, xp=0, attrs=Attributes(14, 12, 10), skills={},
        hp=20, max_hp=20, loadout=Loadout('malla', 'mediano', 'espada_larga'), money=gold(10),
        items=(Carried('espada_larga', SWORD, 1, equipped=True), Carried('armadura_malla', MAIL, 1, equipped=True),
               Carried('escudo_mediano', SHIELD, 1, equipped=True), Carried('antorcha', TORCH, 3)),
    )
    base.update(kw)
    return HeroState(**base)


def resolve(intent, h=None, foes=(), world=None, rules=AE_RULESET):
    return resolve_intent(FixedDice([]), h or hero(), foes, intent, rules, world)


SHOP = Surroundings(offers=(Offer('cuerda', ROPE, gold(1)), Offer('mandoble', GREATSWORD, gold(55), stock=1)),
                    buys=True)


def items_of(outcome):
    return {i.ref: (i.quantity, i.equipped) for i in outcome.items}


class MoneyTests(unittest.TestCase):
    def test_monedas(self):
        self.assertEqual((gold(2), silver(3)), (200, 30))
        self.assertEqual(coins(1234), (12, 3, 4))
        self.assertEqual(coins(0), (0, 0, 0))
        for bad in (-1, 1.5, True):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                coins(bad)

    def test_dinero_inicial_2d10_mo(self):
        money, roll = starting_money(FixedDice([7, 5]))
        self.assertEqual((money, roll.total), (gold(12), 12))

    def test_precio_de_venta_a_la_mitad_redondeando_hacia_abajo(self):
        self.assertEqual(sell_price(gold(15)), gold(15) // 2)
        self.assertEqual(sell_price(1), 0)
        self.assertEqual(sell_price(10, Ruleset(sell_percent=100)), 10)

    def test_vender_no_puede_dar_mas_de_lo_que_vale(self):
        with self.assertRaises(ValueError):
            Ruleset(sell_percent=150)

    def test_cada_clase_tiene_pack(self):
        self.assertEqual(set(STARTER_PACKS), set(CLASSES))
        for pack in (COMMON_PACK, *STARTER_PACKS.values()):
            for ref, quantity in pack:
                self.assertTrue(ref and type(quantity) is int and quantity >= 1, (ref, quantity))
        self.assertEqual(STARTER_KITS['clerigo'].shield, 'mediano')  # «Pack Clérigo: escudo medio»


class ItemStateTests(unittest.TestCase):
    def test_tipos_y_bases(self):
        self.assertEqual(SWORD.slot, 'weapon')
        self.assertIsNone(ROPE.slot)
        for args in (('pocion', 1), ('weapon', 1), ('weapon', 1, 'cuero'), ('gear', 1, 'daga'),
                     ('gear', -1), ('gear', 1.5)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                ItemSpec(*args)

    def test_objetos_del_heroe(self):
        with self.assertRaises(ValueError):  # la cuerda no se lleva puesta
            Carried('cuerda', ROPE, 1, equipped=True)
        with self.assertRaises(ValueError):
            Carried('cuerda', ROPE, 0)
        with self.assertRaises(ValueError):  # mismo objeto dos veces
            hero(items=(Carried('cuerda', ROPE, 1), Carried('cuerda', ROPE, 2)))
        with self.assertRaises(ValueError):  # dos armas en la mano
            hero(items=(Carried('espada_larga', SWORD, 1, True), Carried('mandoble', GREATSWORD, 1, True)))
        with self.assertRaises(ValueError):
            hero(money=-1)

    def test_el_sitio_no_admite_referencias_repetidas(self):
        with self.assertRaises(ValueError):
            Surroundings(exits=(Exit('posada', 1), Exit('posada', 2)))


class StateConsistencyTests(unittest.TestCase):
    """E2 y E3: el equipo puesto sale de los objetos, y un estado imposible se rechaza antes de
    resolver nada (no a mitad del turno)."""

    def test_sin_loadout_el_equipo_sale_de_los_objetos_puestos(self):
        self.assertEqual(hero(loadout=None).loadout, Loadout('malla', 'mediano', 'espada_larga'))
        self.assertEqual(hero(loadout=None, items=()).loadout, Loadout())
        self.assertEqual(loadout_of(hero().items), hero().loadout)

    def test_un_equipo_que_no_coincide_con_los_objetos_se_rechaza(self):
        # El «escudo fantasma»: el equipo dice escudo, pero no lleva ninguno puesto.
        with self.assertRaises(ValueError):
            hero(items=hero().items[:2])

    def test_estados_que_no_se_pueden_construir(self):
        for kw in ({'class_key': 'pirata'}, {'level': 0}, {'xp': -1}, {'hp': 21}):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                hero(**kw)

    def test_estados_que_el_reglamento_no_admite(self):
        for kw in ({'level': AE_RULESET.max_level + 1}, {'xp': 10}):  # nivel 1: con 10 PX ya habría subido
            with self.subTest(kw=kw), self.assertRaises(StateError) as error:
                resolve(Intent('converse'), h=hero(**kw))
            self.assertEqual(error.exception.code, 'invalid_state')
        check_state(hero(xp=9))
        check_state(hero(level=AE_RULESET.max_level, xp=0))


class WorldIntentTests(unittest.TestCase):
    def test_campos_de_cada_accion(self):
        self.assertEqual(Intent('buy', item_id='cuerda', shop_id='tienda').quantity, 1)
        for kwargs in ({'action': 'move'}, {'action': 'buy', 'item_id': 'cuerda'},
                       {'action': 'buy', 'item_id': 'cuerda', 'shop_id': 't', 'quantity': 0},
                       {'action': 'sell', 'item_id': 'cuerda', 'shop_id': 't', 'quantity': True},
                       {'action': 'equip', 'item_id': ' '}, {'action': 'equip', 'item_id': 'x', 'quantity': 2},
                       {'action': 'move', 'place_id': 'posada', 'item_id': 'cuerda'},
                       {'action': 'attack', 'target_id': 'lobo_1', 'place_id': 'posada'}):
            with self.subTest(kwargs=kwargs), self.assertRaises(IntentError):
                Intent(**kwargs)

    def test_el_interprete_no_puede_proponerlas(self):
        """S7: mover, comprar o equipar solo llegan de los botones; el modelo no puede inventarlos."""
        for raw in ({'action': 'move'}, {'action': 'buy'}, {'action': 'equip'},
                    {'action': 'converse', 'item_id': 'cuerda'}):
            with self.subTest(raw=raw), self.assertRaises(IntentError):
                validate_intent(raw)
        self.assertEqual(set(WORLD_ACTIONS), {'move', 'buy', 'sell', 'equip', 'unequip'})


class MoveTests(unittest.TestCase):
    WORLD = Surroundings(exits=(Exit('posada', 2), Exit('bosque', 90)))

    def test_ir_a_un_lugar_con_camino(self):
        outcome = resolve(Intent('move', place_id='bosque'), world=self.WORLD)
        self.assertEqual(outcome.place, 'bosque')
        self.assertEqual(outcome.elapsed_seconds, 90 * 60)
        self.assertEqual(outcome.events, ({'type': 'move', 'place': 'bosque', 'minutes': 90},))
        self.assertTrue(outcome.state_changed)
        self.assertIsNone(outcome.money)

    def test_sin_camino_no_se_puede_ir(self):
        with self.assertRaises(ActionError) as error:
            resolve(Intent('move', place_id='castillo'), world=self.WORLD)
        self.assertEqual(error.exception.code, 'no_exit')
        with self.assertRaises(ActionError):  # sin sitio no hay caminos
            resolve(Intent('move', place_id='posada'))

    def test_no_se_huye_caminando(self):
        with self.assertRaises(ActionError) as error:
            resolve(Intent('move', place_id='posada'), foes=[wolf(initiative=None)], world=self.WORLD)
        self.assertEqual(error.exception.code, 'foes_near')

    def test_con_los_enemigos_derrotados_si(self):
        outcome = resolve(Intent('move', place_id='posada'), foes=[wolf(hp=0, initiative=None)], world=self.WORLD)
        self.assertEqual(outcome.place, 'posada')

    def test_moribundo_no_se_mueve(self):
        with self.assertRaises(ActionError) as error:
            resolve(Intent('move', place_id='posada'), h=hero(hp=-2), world=self.WORLD)
        self.assertEqual(error.exception.code, 'hero_down')


class BuyTests(unittest.TestCase):
    def test_comprar(self):
        outcome = resolve(Intent('buy', item_id='cuerda', shop_id='t', quantity=3), world=SHOP)
        self.assertEqual(outcome.money, gold(7))
        self.assertEqual(items_of(outcome)['cuerda'], (3, False))
        self.assertEqual(outcome.bought, (('cuerda', 3),))
        self.assertEqual(outcome.events, ({'type': 'buy', 'item': 'cuerda', 'quantity': 3, 'cost': gold(3)},))
        self.assertEqual(outcome.elapsed_seconds, AE_RULESET.trade_seconds)

    def test_el_tope_de_unidades_es_el_del_reglamento(self):
        """E7: lo comprueba el motor al resolver, con el reglamento que recibe."""
        rich = hero(money=gold(1000))
        hundred = Intent('buy', item_id='cuerda', shop_id='t', quantity=100)
        with self.assertRaises(IntentError):
            resolve(hundred, h=rich, world=SHOP)
        self.assertEqual(resolve(hundred, h=rich, world=SHOP, rules=Ruleset(max_quantity=200)).bought,
                         (('cuerda', 100),))

    def test_nunca_cuesta_menos_de_lo_que_paga_la_venta(self):
        """E5: con un precio por debajo de lo que paga el comerciante, comprar y vender daría dinero."""
        cheap = Surroundings(offers=(Offer('mandoble', GREATSWORD, gold(5)),), buys=True)
        rich = hero(money=gold(100))
        bought = resolve(Intent('buy', item_id='mandoble', shop_id='t'), h=rich, world=cheap)
        self.assertEqual(bought.money, gold(100) - sell_price(GREATSWORD.value))
        after = replace(rich, money=bought.money, items=bought.items)
        sold = resolve(Intent('sell', item_id='mandoble', shop_id='t'), h=after, world=cheap)
        self.assertEqual(sold.money, gold(100))  # ni gana ni pierde
        self.assertEqual(buy_price(gold(5), gold(50)), gold(25))
        self.assertEqual(buy_price(gold(55), gold(50)), gold(55))  # un precio normal no cambia

    def test_lo_comprado_se_suma_a_lo_que_ya_lleva(self):
        torches = Surroundings(offers=(Offer('antorcha', TORCH, 2),))
        outcome = resolve(Intent('buy', item_id='antorcha', shop_id='t', quantity=2), world=torches)
        self.assertEqual(items_of(outcome)['antorcha'], (5, False))
        self.assertEqual(outcome.money, gold(10) - 4)

    def test_justo_con_el_dinero_que_tiene(self):
        outcome = resolve(Intent('buy', item_id='cuerda', shop_id='t', quantity=10), world=SHOP)
        self.assertEqual(outcome.money, 0)

    def test_rechazos(self):
        cases = [
            (Intent('buy', item_id='cuerda', shop_id='t', quantity=11), SHOP, 'not_enough_money'),
            (Intent('buy', item_id='mandoble', shop_id='t'), SHOP, 'not_enough_money'),
            (Intent('buy', item_id='daga', shop_id='t'), SHOP, 'not_for_sale'),
            (Intent('buy', item_id='cuerda', shop_id='t'), Surroundings(), 'not_for_sale'),
        ]
        for intent, world, code in cases:
            with self.subTest(code=code), self.assertRaises(ActionError) as error:
                resolve(intent, world=world)
            self.assertEqual(error.exception.code, code)

    def test_existencias(self):
        rich = hero(money=gold(200))
        with self.assertRaises(ActionError) as error:
            resolve(Intent('buy', item_id='mandoble', shop_id='t', quantity=2), h=rich, world=SHOP)
        self.assertEqual((error.exception.code, error.exception.params['stock']), ('out_of_stock', 1))
        outcome = resolve(Intent('buy', item_id='mandoble', shop_id='t'), h=rich, world=SHOP)
        self.assertEqual(outcome.bought, (('mandoble', 1),))
        self.assertEqual(items_of(outcome)['mandoble'], (1, False))  # comprar no es equiparse

    def test_no_se_comercia_en_combate(self):
        with self.assertRaises(ActionError) as error:
            resolve(Intent('buy', item_id='cuerda', shop_id='t'), foes=[wolf()], world=SHOP)
        self.assertEqual(error.exception.code, 'foes_near')


class SellTests(unittest.TestCase):
    def test_vender_a_mitad_de_su_valor(self):
        outcome = resolve(Intent('sell', item_id='antorcha', shop_id='t', quantity=2), world=SHOP)
        self.assertEqual(outcome.money, gold(10))  # una antorcha vale 1 mc: la mitad, redondeando, 0
        self.assertEqual(items_of(outcome)['antorcha'], (1, False))
        h = hero(items=(*hero().items, Carried('cuerda', ROPE, 1)))
        outcome = resolve(Intent('sell', item_id='cuerda', shop_id='t'), h=h, world=SHOP)
        self.assertEqual(outcome.money, gold(10) + gold(1) // 2)
        self.assertNotIn('cuerda', items_of(outcome))  # la última unidad desaparece
        self.assertEqual(outcome.events[0], {'type': 'sell', 'item': 'cuerda', 'quantity': 1, 'gain': 50})

    def test_rechazos(self):
        cases = [
            (Intent('sell', item_id='antorcha', shop_id='t'), Surroundings(), 'no_buyer'),
            (Intent('sell', item_id='cuerda', shop_id='t'), SHOP, 'not_carried'),
            (Intent('sell', item_id='antorcha', shop_id='t', quantity=4), SHOP, 'not_enough_items'),
            (Intent('sell', item_id='espada_larga', shop_id='t'), SHOP, 'sell_equipped'),
        ]
        for intent, world, code in cases:
            with self.subTest(code=code), self.assertRaises(ActionError) as error:
                resolve(intent, world=world)
            self.assertEqual(error.exception.code, code)

    def test_de_tres_dagas_se_pueden_vender_las_dos_que_no_lleva(self):
        dagger = ItemSpec('weapon', gold(2), 'daga')
        h = hero(loadout=None, items=(Carried('daga', dagger, 3, equipped=True),))
        outcome = resolve(Intent('sell', item_id='daga', shop_id='t', quantity=2), h=h, world=SHOP)
        self.assertEqual(items_of(outcome)['daga'], (1, True))
        with self.assertRaises(ActionError):
            resolve(Intent('sell', item_id='daga', shop_id='t', quantity=3), h=h, world=SHOP)


class EquipTests(unittest.TestCase):
    def test_equiparse_sustituye_lo_que_habia_en_ese_hueco(self):
        h = hero(loadout=Loadout('malla', None, 'espada_larga'),
                 items=(*hero().items[:2], Carried('escudo_mediano', SHIELD, 1),
                        Carried('daga', ItemSpec('weapon', 200, 'daga'), 1)))
        outcome = resolve(Intent('equip', item_id='daga'), h=h)
        self.assertEqual(outcome.loadout, Loadout('malla', None, 'daga'))
        self.assertEqual(items_of(outcome)['daga'], (1, True))
        self.assertEqual(items_of(outcome)['espada_larga'], (1, False))
        self.assertEqual(items_of(outcome)['armadura_malla'], (1, True))  # lo de otros huecos sigue puesto
        self.assertEqual(outcome.events, ({'type': 'equip', 'item': 'daga', 'slot': 'weapon'},))
        self.assertEqual(outcome.elapsed_seconds, AE_RULESET.equip_seconds)
        # La CA y el daño los vuelve a calcular el motor con el equipo nuevo.
        self.assertEqual(h.combatant.damage.sides, 10)
        self.assertEqual(replace(h, loadout=outcome.loadout, items=outcome.items).combatant.damage.sides, 6)

    def test_quitarse_algo(self):
        outcome = resolve(Intent('unequip', item_id='escudo_mediano'))
        self.assertEqual(outcome.loadout, Loadout('malla', None, 'espada_larga'))
        self.assertEqual(items_of(outcome)['escudo_mediano'], (1, False))
        self.assertEqual(replace(hero(), loadout=outcome.loadout, items=outcome.items).combatant.armor_class,
                         hero().combatant.armor_class - 2)
        with self.assertRaises(ActionError) as error:
            resolve(Intent('unequip', item_id='antorcha'))
        self.assertEqual(error.exception.code, 'not_equipped')

    def test_rechazos(self):
        cases = [
            (hero(), 'antorcha', 'not_equippable'),
            (hero(), 'espada_larga', 'already_equipped'),
            (hero(), 'cuerda', 'not_carried'),
            # Un mandoble no deja mano para el escudo: hay que quitarse lo que ya estaba puesto (E4).
            (hero(items=(*hero().items, Carried('mandoble', GREATSWORD, 1))), 'mandoble', 'two_handed_shield'),
            (hero(loadout=None,
                  items=(Carried('mandoble', GREATSWORD, 1, equipped=True), Carried('escudo_mediano', SHIELD, 1))),
             'escudo_mediano', 'shield_two_handed'),
            # El mago solo lleva armadura de tela.
            (hero(class_key='mago', loadout=Loadout(), items=(Carried('armadura_malla', MAIL, 1),)),
             'armadura_malla', 'class_cannot_use'),
            (hero(class_key='mago', loadout=Loadout(), items=(Carried('escudo_mediano', SHIELD, 1),)),
             'escudo_mediano', 'class_cannot_use'),
        ]
        for h, ref, code in cases:
            with self.subTest(code=code, ref=ref), self.assertRaises(ActionError) as error:
                resolve(Intent('equip', item_id=ref), h=h)
            self.assertEqual(error.exception.code, code)

    def test_sin_escudo_si_puede_empunar_el_mandoble(self):
        h = hero(loadout=Loadout('malla', None, 'espada_larga'),
                 items=(*hero().items[:2], Carried('escudo_mediano', SHIELD, 1), Carried('mandoble', GREATSWORD, 1)))
        outcome = resolve(Intent('equip', item_id='mandoble'), h=h)
        self.assertEqual(outcome.loadout, Loadout('malla', None, 'mandoble'))

    def test_no_se_cambia_de_equipo_en_combate(self):
        with self.assertRaises(ActionError) as error:
            resolve(Intent('unequip', item_id='escudo_mediano'), foes=[wolf()])
        self.assertEqual(error.exception.code, 'foes_near')


if __name__ == '__main__':
    unittest.main()
