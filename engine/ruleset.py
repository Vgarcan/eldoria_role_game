"""Todos los números del reglamento en un solo sitio (M10).

Cambiar una regla es cambiar el `Ruleset`. Este módulo no depende de ningún otro del motor
salvo los dados, para que `state`, `character` y `rules` puedan usarlo sin ciclos.
Los valores marcados «AMBIGUO» o «PROVISIONAL» están explicados en
docs/reglas_aventuras_epicas.md.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

from .dice import DiceSpec


class Difficulty(IntEnum):
    """Dificultades de las pruebas de habilidad."""

    EASY = 10
    MEDIUM = 15
    HARD = 20


@dataclass(frozen=True)
class Ruleset:
    # Tiradas
    check_dice: DiceSpec = DiceSpec(2, 10)   # habilidades, salvaciones e iniciativa
    attack_dice: DiceSpec = DiceSpec(2, 10)
    crit_min: int = 19                       # suma natural de los dados >= 19
    min_damage: int = 1                      # un impacto hace al menos 1 de daño (regla del SRD)

    # Creación del héroe
    attribute_dice: DiceSpec = DiceSpec(4, 6)  # cada atributo: 4d6…
    attribute_dice_kept: int = 3             # …quedándose con los 3 mayores (se descarta el menor)

    # Progresión
    xp_per_level: int = 10                   # PX para subir = 10 × nivel actual
    max_level: int = 20
    hp_die: int = 6                          # PV iniciales = FUE + 1d6; al subir, +1d6 + bono de FUE
    min_hp_per_level: int = 1                # al subir se gana al menos esto, aunque el bono de FUE reste
    attribute_point_every: int = 3           # +1 punto de atributo en niveles múltiplos de 3
    skill_points_per_level: int = 4
    extra_action_every: int = 5              # +1 acción por turno cada 5 niveles (AMBIGUO)
    class_bonus_every: int = 5               # guerrero +1, pícaro y explorador +2, cada 5 niveles

    # Vida y muerte
    hero_dies_at: int = -10                  # los personajes mueren a −10 PV
    monster_dies_at: int = 0                 # AMBIGUO: el manual solo define la muerte de personajes
    stabilize_dc: int = int(Difficulty.EASY)  # regla propia: Sanación/Hierbas contra 10
    stabilized_hp: int = 1                   # regla propia: al estabilizarse, recobra el sentido con 1 PV
    bleed_per_failure: int = 1               # regla propia: cada fallo al estabilizarse resta 1 PV

    # Pruebas
    default_difficulty: int = int(Difficulty.MEDIUM)  # la que usa el motor si nadie dice otra cosa
    flee_dc: int = int(Difficulty.MEDIUM)             # huir: Atletismo contra 15

    # Tiempo (segundos de juego). PROVISIONAL hasta diseñar la jornada.
    round_seconds: int = 6                   # una ronda de combate
    skill_check_seconds: int = 10 * 60       # una prueba fuera de combate
    rest_seconds: int = 8 * 60 * 60          # descansar
    trade_seconds: int = 5 * 60              # comprar o vender
    equip_seconds: int = 60                  # ponerse o quitarse una pieza de equipo

    # Economía. Todo el dinero va en monedas de cobre (engine/economy.py: 1 mo = 10 mp = 100 mc).
    starting_gold: DiceSpec = DiceSpec(2, 10)  # mo con que empieza el héroe: las del pack de inicio
    sell_percent: int = 50                   # PROVISIONAL: lo que paga un comerciante, % del valor
    max_quantity: int = 99                   # unidades como mucho en una compra o una venta

    def __post_init__(self):
        for name in ('xp_per_level', 'max_level', 'hp_die', 'attribute_point_every', 'skill_points_per_level',
                     'extra_action_every', 'class_bonus_every', 'min_damage', 'round_seconds',
                     'skill_check_seconds', 'rest_seconds', 'trade_seconds', 'equip_seconds',
                     'sell_percent', 'max_quantity', 'attribute_dice_kept', 'stabilized_hp',
                     'bleed_per_failure'):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f'{name} debe ser un entero >= 1')
        if type(self.min_hp_per_level) is not int or self.min_hp_per_level < 0:
            raise ValueError('min_hp_per_level debe ser un entero >= 0')
        if self.attribute_dice.modifier or self.attribute_dice_kept > self.attribute_dice.count:
            raise ValueError('attribute_dice no lleva modificador y attribute_dice_kept no pasa de sus dados')
        if self.sell_percent > 100:
            raise ValueError('sell_percent no puede pasar de 100: vender no puede dar más de lo que vale')
        natural_max = self.attack_dice.count * self.attack_dice.sides
        if not self.attack_dice.count <= self.crit_min <= natural_max:
            raise ValueError(f'crit_min debe estar entre {self.attack_dice.count} y {natural_max}')
        if not self.hero_dies_at <= self.monster_dies_at <= 0:
            raise ValueError('Los umbrales de muerte deben cumplir hero_dies_at <= monster_dies_at <= 0')
        for name in ('stabilize_dc', 'default_difficulty', 'flee_dc'):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value not in {int(d) for d in Difficulty}:
                raise ValueError(f'{name} debe ser una de las dificultades {[int(d) for d in Difficulty]}')


AE_RULESET = Ruleset()
