"""Dinero: monedas, dinero inicial y precio de venta.

Todo el dinero se guarda en monedas de cobre (mc). El manual usa monedas de oro (mo) y de
plata (mp) sin dar el cambio. DECISIÓN DE DISEÑO: el habitual, 1 mo = 10 mp = 100 mc
(docs/reglas_aventuras_epicas.md).
"""
from __future__ import annotations

from .dice import DiceRoll, DiceRoller
from .ruleset import AE_RULESET, Ruleset

COPPER_PER_SILVER = 10
COPPER_PER_GOLD = 100


def gold(amount: int) -> int:
    """Monedas de oro, en cobre."""
    return amount * COPPER_PER_GOLD


def silver(amount: int) -> int:
    """Monedas de plata, en cobre."""
    return amount * COPPER_PER_SILVER


def coins(copper: int) -> tuple[int, int, int]:
    """(mo, mp, mc) de una cantidad en cobre, con el menor número de monedas."""
    if type(copper) is not int or copper < 0:
        raise ValueError(f'Cantidad de dinero no válida: {copper!r}')
    gold_coins, rest = divmod(copper, COPPER_PER_GOLD)
    silver_coins, copper_coins = divmod(rest, COPPER_PER_SILVER)
    return gold_coins, silver_coins, copper_coins


def starting_money(dice: DiceRoller, rules: Ruleset = AE_RULESET) -> tuple[int, DiceRoll]:
    """Dinero inicial (en cobre) y la tirada: las 2d10 mo de los packs de inicio del manual.

    AMBIGUO: el manual también da dinero según la clase social (docs/reglas_aventuras_epicas.md).
    """
    roll = dice.roll(rules.starting_gold)
    return gold(roll.total), roll


def sell_price(value: int, rules: Ruleset = AE_RULESET) -> int:
    """Lo que paga un comerciante por una unidad que vale `value` (redondeando hacia abajo)."""
    return value * rules.sell_percent // 100


def buy_price(price: int, value: int, rules: Ruleset = AE_RULESET) -> int:
    """Lo que cuesta comprar una unidad: el precio de la tienda, pero nunca menos de lo que paga un
    comerciante al venderla. Si no, comprar y volver a vender daría dinero sin fin."""
    return max(price, sell_price(value, rules))
