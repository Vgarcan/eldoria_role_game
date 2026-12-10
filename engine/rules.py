"""Resolución de acciones según «Aventuras Épicas» (OGL 1.0a).

Los números viven en `Ruleset` (engine/ruleset.py); cambiar una regla es cambiar el
`Ruleset`. Los puntos ambiguos del manual están marcados «AMBIGUO» (ver
docs/reglas_aventuras_epicas.md). El combate por rondas está en engine/combat.py.
"""
from __future__ import annotations

from .dice import DiceRoll, DiceRoller, DiceSpec
from .results import AttackResult, CheckResult, LevelUp, ProgressResult
from .ruleset import AE_RULESET, Difficulty, Ruleset  # noqa: F401 - se importan también desde aquí
from .state import Combatant, HeroProgress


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

    Un impacto hace como mínimo `rules.min_damage` (1), aunque las penalizaciones dejen el
    daño en 0 o menos (M13, como en el SRD del que deriva el manual). Quien está fuera de
    combate (PV <= 0) no ataca; un objetivo muerto no puede ser atacado.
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
        damage = max(rules.min_damage, attacker.damage.maximum)
    elif hit:
        damage_roll = dice.roll(attacker.damage)
        damage = max(rules.min_damage, damage_roll.total)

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
    hp_die: int | None = None,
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

    hp_die = hp_die or rules.hp_die
    level, xp, hp, max_hp = hero.level, hero.xp, hero.hp, hero.max_hp
    level_ups = []
    gained = amount if level < rules.max_level else 0  # en el nivel máximo no se acumulan
    if level < rules.max_level:
        xp += amount
        while level < rules.max_level and xp >= xp_to_next_level(level, rules):
            xp -= xp_to_next_level(level, rules)
            level += 1
            hp_roll = dice.roll(DiceSpec(1, hp_die))
            gain = max(rules.min_hp_per_level, hp_roll.total + fue_bonus)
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
