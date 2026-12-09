"""Resolución de acciones según «Aventuras Épicas» (OGL 1.0a).

Los números viven en `Ruleset`; cambiar una regla es cambiar el `Ruleset`.
Los puntos ambiguos del manual están marcados «AMBIGUO» (ver
docs/reglas_aventuras_epicas.md).
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

from .dice import DiceRoll, DiceRoller, DiceSpec
from .results import AttackResult, CheckResult, CombatRoundResult, LevelUp, ProgressResult
from .state import Combatant, HeroProgress


class Difficulty(IntEnum):
    """Dificultades de habilidad elegidas por el máster."""

    EASY = 10
    MEDIUM = 15
    HARD = 20


@dataclass(frozen=True)
class Ruleset:
    check_dice: DiceSpec = DiceSpec(2, 10)   # habilidades, salvaciones e iniciativa
    attack_dice: DiceSpec = DiceSpec(2, 10)
    crit_min: int = 19                       # suma natural de los dados >= 19
    xp_per_level: int = 10                   # PX para subir = 10 × nivel actual
    max_level: int = 20
    attribute_point_every: int = 3
    skill_points_per_level: int = 4
    extra_action_every: int = 5

    def __post_init__(self):
        for name in ('xp_per_level', 'max_level', 'attribute_point_every', 'skill_points_per_level',
                     'extra_action_every'):
            if not isinstance(getattr(self, name), int) or getattr(self, name) < 1:
                raise ValueError(f'{name} debe ser un entero >= 1')
        natural_max = self.attack_dice.count * self.attack_dice.sides
        if not self.attack_dice.count <= self.crit_min <= natural_max:
            raise ValueError(f'crit_min debe estar entre {self.attack_dice.count} y {natural_max}')


AE_RULESET = Ruleset()


def resolve_check(
    dice: DiceRoller, *, bonus: int, difficulty: int, rules: Ruleset = AE_RULESET,
) -> CheckResult:
    """Habilidad/salvación: 2d10 + nivel de habilidad + bono de atributo >= dificultad.

    `bonus` ya incluye nivel de habilidad, bono de atributo y bonos de clase.
    """
    roll = dice.roll(rules.check_dice.with_modifier(bonus))
    return CheckResult(roll=roll, difficulty=int(difficulty))


def roll_initiative(dice: DiceRoller, des_bonus: int, rules: Ruleset = AE_RULESET) -> DiceRoll:
    return dice.roll(rules.check_dice.with_modifier(des_bonus))


def actions_per_turn(level: int, rules: Ruleset = AE_RULESET) -> int:
    """Acciones por turno: +1 cada 5 niveles.

    AMBIGUO: el manual dice «nivel 5 (2)» en Subida de nivel pero «6 (2), 11 (3)» en
    Combate (por DG). Se sigue la de Subida de nivel.
    """
    return 1 + level // rules.extra_action_every


def resolve_attack(
    dice: DiceRoller, attacker: Combatant, target: Combatant, rules: Ruleset = AE_RULESET,
) -> AttackResult:
    """2d10 + bono >= CA impacta. Suma natural 19-20: crítico automático, daño máximo.

    Quien está fuera de combate (PV <= 0) no ataca; un objetivo muerto no puede ser atacado.
    """
    if attacker.is_down:
        raise ValueError(f'{attacker.name} está fuera de combate y no puede atacar')
    if target.is_dead:
        raise ValueError(f'{target.name} ya está muerto')

    attack_roll = dice.roll(rules.attack_dice.with_modifier(attacker.attack_bonus))
    # AMBIGUO: «20 o 19 natural» se interpreta sobre la suma de los dos d10 (sin bonos).
    critical = sum(attack_roll.rolls) >= rules.crit_min
    hit = critical or attack_roll.total >= target.armor_class

    damage_roll = None
    damage = 0
    if critical:
        damage = max(0, attacker.damage.maximum)
    elif hit:
        damage_roll = dice.roll(attacker.damage)
        damage = max(0, damage_roll.total)

    return AttackResult(
        attacker=attacker.name,
        attack_roll=attack_roll,
        target_armor_class=target.armor_class,
        critical=critical,
        hit=hit,
        damage_roll=damage_roll,
        damage=damage,
        target_before=target,
        target_after=target.with_hp(target.hp - damage),  # with_hp no baja del umbral de muerte
    )


def resolve_combat_round(
    dice: DiceRoller, player: Combatant, enemy: Combatant, rules: Ruleset = AE_RULESET,
) -> CombatRoundResult:
    """Ronda: ataca el jugador; si el enemigo sigue en pie, contraataca.

    Simplificación del motor mínimo: una acción por bando; la iniciativa y las acciones
    extra se añadirán con el sistema de turnos.
    """
    player_attack = resolve_attack(dice, player, enemy, rules)
    enemy_after = player_attack.target_after

    if enemy_after.is_down:
        return CombatRoundResult(player_attack, None, player, enemy_after)

    enemy_attack = resolve_attack(dice, enemy_after, player, rules)
    return CombatRoundResult(player_attack, enemy_attack, enemy_attack.target_after, enemy_after)


def xp_to_next_level(level: int, rules: Ruleset = AE_RULESET) -> int:
    """PX para subir = 10 × nivel actual (nivel 1 = 10 ... nivel 20 = 200)."""
    if level < 1:
        raise ValueError('level debe ser >= 1')
    return rules.xp_per_level * level


def grant_xp(
    dice: DiceRoller,
    hero: HeroProgress,
    amount: int,
    *,
    fue_bonus: int,
    hp_die: int = 6,
    rules: Ruleset = AE_RULESET,
) -> ProgressResult:
    """Suma PX y aplica las subidas de nivel que correspondan.

    Cada nivel: +1d6 + bono de FUE a los PV máximos (mínimo +1; AMBIGUO) y a los PV
    actuales (no cura por completo; AMBIGUO), +4 puntos de habilidad y, en niveles
    múltiplos de 3, +1 punto de atributo a elegir. En el nivel máximo no se acumulan
    más PX. `fue_bonus` es el del héroe antes de repartir puntos de atributo.
    """
    if amount < 0:
        raise ValueError('Los PX ganados no pueden ser negativos')
    if hero.level > rules.max_level:
        raise ValueError(f'Nivel {hero.level} por encima del máximo ({rules.max_level})')
    if hero.level < rules.max_level and hero.xp >= xp_to_next_level(hero.level, rules):
        raise ValueError('Progreso incoherente: los PX ya alcanzaban el siguiente nivel')

    level, xp, hp, max_hp = hero.level, hero.xp, hero.hp, hero.max_hp
    level_ups = []
    gained = amount if level < rules.max_level else 0  # en el nivel máximo no se acumulan
    if level < rules.max_level:
        xp += amount
        while level < rules.max_level and xp >= xp_to_next_level(level, rules):
            xp -= xp_to_next_level(level, rules)
            level += 1
            hp_roll = dice.roll(DiceSpec(1, hp_die))
            gain = max(1, hp_roll.total + fue_bonus)
            max_hp += gain
            hp += gain
            level_ups.append(LevelUp(
                new_level=level,
                hp_roll=hp_roll,
                hp_gained=gain,
                attribute_points=1 if level % rules.attribute_point_every == 0 else 0,
                skill_points=rules.skill_points_per_level,
            ))
        if level >= rules.max_level:
            xp = 0

    after = HeroProgress(level=level, xp=xp, hp=hp, max_hp=max_hp)
    return ProgressResult(before=hero, after=after, xp_gained=gained, level_ups=tuple(level_ups))
