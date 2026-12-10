"""Atributos, rasgos derivados y perfiles de ataque según «Aventuras Épicas»."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .catalog import ARMORS, ATTRIBUTE_KEYS, CLASSES, RACES, SHIELDS, SKILLS, WEAPONS, WeaponDef
from .dice import DiceRoll, DiceRoller, DiceSpec
from .ruleset import AE_RULESET, Ruleset

UNARMED = 'pelea'  # sin arma se pelea con los puños


def attribute_bonus(value: int) -> int:
    """Bono de atributo = (atributo - 10) / 2, redondeando hacia abajo."""
    return (value - 10) // 2


@dataclass(frozen=True)
class Attributes:
    fue: int
    des: int
    men: int

    def __post_init__(self):
        for key in ATTRIBUTE_KEYS:
            if getattr(self, key) < 1:
                raise ValueError(f'{key} debe ser >= 1')

    def value(self, key: str) -> int:
        if key not in ATTRIBUTE_KEYS:
            raise ValueError(f'Atributo desconocido: {key!r}')
        return getattr(self, key)

    def bonus(self, key: str) -> int:
        return attribute_bonus(self.value(key))

    @property
    def fue_bonus(self) -> int:
        return attribute_bonus(self.fue)

    @property
    def des_bonus(self) -> int:
        return attribute_bonus(self.des)

    @property
    def men_bonus(self) -> int:
        return attribute_bonus(self.men)

    def plus(self, **delta: int) -> Attributes:
        for key in delta:
            if key not in ATTRIBUTE_KEYS:
                raise ValueError(f'Atributo desconocido: {key!r}')
        return Attributes(**{k: self.value(k) + delta.get(k, 0) for k in ATTRIBUTE_KEYS})


# ------------------------------------------------------------- Generación
@dataclass(frozen=True)
class AttributeRoll:
    """Tirada de un atributo (en Aventuras Épicas, 4d6 descartando el más bajo). Conserva la tirada real."""

    roll: DiceRoll
    kept: tuple[int, ...]
    dropped: tuple[int, ...]

    @property
    def value(self) -> int:
        return sum(self.kept)


def roll_attribute(dice: DiceRoller, rules: Ruleset = AE_RULESET) -> AttributeRoll:
    roll = dice.roll(rules.attribute_dice)
    ordered = sorted(roll.rolls)
    cut = len(ordered) - rules.attribute_dice_kept
    return AttributeRoll(roll=roll, kept=tuple(ordered[cut:]), dropped=tuple(ordered[:cut]))


def roll_attribute_set(
    dice: DiceRoller, rules: Ruleset = AE_RULESET,
) -> tuple[AttributeRoll, AttributeRoll, AttributeRoll]:
    """Tres tiradas; el jugador las asigna a FUE/DES/MEN a su gusto (o en orden)."""
    return roll_attribute(dice, rules), roll_attribute(dice, rules), roll_attribute(dice, rules)


def assign_attributes(rolls: tuple[int, int, int], class_key: str) -> Attributes:
    """Reparte tres valores (el mayor al atributo principal de la clase).

    DECISIÓN DE DISEÑO: el manual permite asignar a gusto; aquí el reparto es automático.
    """
    if class_key not in CLASSES:
        raise ValueError(f'Clase desconocida: {class_key!r}')
    if len(rolls) != 3:
        raise ValueError('Se esperan tres valores')
    ordered = sorted(rolls, reverse=True)
    return Attributes(**dict(zip(CLASSES[class_key].attribute_order, ordered, strict=True)))


def apply_race(attrs: Attributes, race_key: str, choices: tuple[str, ...] = ()) -> Attributes:
    """Aplica el modificador racial. `choices` son las elecciones del jugador."""
    if race_key not in RACES:
        raise ValueError(f'Raza desconocida: {race_key!r}')
    for choice in choices:
        if choice not in ATTRIBUTE_KEYS:
            raise ValueError(f'Atributo desconocido: {choice!r}')

    def need(count: int):
        if len(choices) != count:
            raise ValueError(f'{race_key} requiere {count} elección(es); recibidas {len(choices)}')

    if race_key == 'humano':          # +1 a dos atributos diferentes
        need(2)
        if choices[0] == choices[1]:
            raise ValueError('Los dos atributos deben ser diferentes')
        return attrs.plus(**{c: 1 for c in choices})
    if race_key == 'elfo':            # +2 MEN o +2 DES
        need(1)
        if choices[0] not in ('men', 'des'):
            raise ValueError('El elfo elige MEN o DES')
        return attrs.plus(**{choices[0]: 2})
    if race_key == 'semielfo':        # +1 DES y +1 a otro atributo distinto
        need(1)
        if choices[0] == 'des':
            raise ValueError('El segundo atributo del semielfo debe ser distinto de DES')
        return attrs.plus(des=1, **{choices[0]: 1})
    need(0)
    return {
        'enano': lambda: attrs.plus(fue=2),
        'mediano': lambda: attrs.plus(des=2),
        'gnomo': lambda: attrs.plus(des=1, men=1),
    }[race_key]()


# --------------------------------------------------------- Puntos de vida
@dataclass(frozen=True)
class HpRoll:
    roll: DiceRoll | None  # None si se tomó el máximo del dado
    total: int


def initial_hp(
    dice: DiceRoller, fue: int, *, hp_die: int | None = None, maximize: bool = False, rules: Ruleset = AE_RULESET,
) -> HpRoll:
    """PV iniciales = valor de FUE (no el bono) + 1d6. `maximize`: regla «Vida al inicio»."""
    hp_die = hp_die or rules.hp_die
    if maximize:
        return HpRoll(roll=None, total=fue + hp_die)
    roll = dice.roll(DiceSpec(1, hp_die))
    return HpRoll(roll=roll, total=fue + roll.total)


# ------------------------------------------------------------------ Magia
def max_mana(attrs: Attributes, level: int) -> int:
    """Maná = MEN + (bono de MEN × nivel)."""
    return attrs.men + attrs.men_bonus * level


def hero_max_mana(class_key: str, attrs: Attributes, level: int) -> int:
    """Maná máximo de un héroe: solo los lanzadores (magos y clérigos) tienen; nunca negativo."""
    if class_key not in CLASSES:
        raise ValueError(f'Clase desconocida: {class_key!r}')
    if CLASSES[class_key].spellcasting is None:
        return 0
    return max(0, max_mana(attrs, level))


def recalculated_mana(class_key: str, attrs: Attributes, level: int, mp: int, max_mp: int) -> tuple[int, int]:
    """Maná (actual, máximo) tras cambiar de nivel o de atributos.

    El máximo se recalcula; el actual sube o baja lo mismo que el máximo, sin salirse de 0..máximo.
    """
    new_max = hero_max_mana(class_key, attrs, level)
    return min(new_max, max(0, mp + new_max - max_mp)), new_max


def spell_mana_cost(spell_level: int, *, favorite: bool = False) -> int:
    """Coste = (nivel de hechizo × 2) + 1; el favorito (nivel >= 1) cuesta 1 menos."""
    if spell_level < 0:
        raise ValueError('spell_level debe ser >= 0')
    if favorite and spell_level < 1:
        raise ValueError('El hechizo favorito empieza en nivel 1')
    return spell_level * 2 + 1 - (1 if favorite else 0)


def max_spell_level(level: int) -> int:
    """Nivel máximo de hechizo = mitad del nivel, redondeando hacia arriba."""
    return (level + 1) // 2


def spell_save_dc(attrs: Attributes, level: int) -> int:
    return 10 + level + attrs.men_bonus


# ------------------------------------------------------- Combate: derivados
def armor_class(des_bonus: int, armor_bonus: int = 0, shield_bonus: int = 0, other: int = 0) -> int:
    """CA = 10 + bono de DES + bono de armadura + bono de escudo (+ otros)."""
    return 10 + des_bonus + armor_bonus + shield_bonus + other


def touch_armor_class(des_bonus: int, other: int = 0) -> int:
    """CA de toque: los ataques de toque ignoran el bono de armadura.

    AMBIGUO: se asume que ignoran también el de escudo.
    """
    return 10 + des_bonus + other


def class_attack_special(class_key: str, level: int, rules: Ruleset = AE_RULESET) -> int:
    """Guerrero: +1 a ataque y daño, +1 más en el nivel 5 y cada 5 niveles."""
    return 1 + level // rules.class_bonus_every if class_key == 'guerrero' else 0


def class_damage_bonus(class_key: str, level: int, *, ranged: bool, rules: Ruleset = AE_RULESET) -> int:
    if class_key == 'guerrero':
        return class_attack_special(class_key, level, rules)
    # AMBIGUO: «+2 en niveles múltiplos de 5». Se interpreta como acumulativo (+2 por cada 5).
    # El del pícaro solo cuerpo a cuerpo y el del explorador siempre, tal como se transcribió
    # del manual (M13: sin fuente que diga otra cosa, no se cambia).
    if class_key == 'picaro' and not ranged:
        return 2 * (level // rules.class_bonus_every)
    if class_key == 'explorador':
        return 2 * (level // rules.class_bonus_every)
    return 0


def magic_attack_bonus(attrs: Attributes, level: int) -> int:
    return attrs.men_bonus + level


@dataclass(frozen=True)
class AttackProfile:
    attack_bonus: int
    damage: DiceSpec  # incluye el modificador de daño


def attack_profile(
    attrs: Attributes, level: int, class_key: str, weapon: WeaponDef, *, dual_wield: bool = False,
    rules: Ruleset = AE_RULESET,
) -> AttackProfile:
    """Bono de ataque y daño de una arma para un personaje.

    - Cuerpo a cuerpo: FUE + nivel + especiales; daño + bono de FUE (×2 a dos manos).
    - Distancia: DES + nivel + especiales; sin bono de FUE al daño.
    - Guerrero/explorador/pícaro con arma ligera: pueden atacar con DES, y entonces no suman
      FUE al daño.
    - Dos armas ligeras: -2 al ataque (guerrero, explorador); pícaro sin penalización.

    Interpretaciones (M13, ver docs/reglas_aventuras_epicas.md):
    - Arma ligera: se usa DES solo si su bono supera al de FUE; a igualdad, FUE, que además
      suma al daño. Así quien tiene más FUE no pelea peor con una daga que un mago.
    - Dos manos: se dobla el *bono* de FUE; una penalización no se dobla.
    """
    if class_key not in CLASSES:
        raise ValueError(f'Clase desconocida: {class_key!r}')
    cls = CLASSES[class_key]
    if dual_wield and (not weapon.light or cls.two_weapon_penalty is None):
        raise ValueError(f'{cls.name} no puede combatir con dos armas de este tipo')

    special = class_attack_special(class_key, level, rules)
    if weapon.ranged:
        attack = attrs.des_bonus + level + special
        damage_mod = class_damage_bonus(class_key, level, ranged=True, rules=rules)
    else:
        uses_dex = weapon.light and cls.light_weapon_uses_dex and attrs.des_bonus > attrs.fue_bonus
        attack = (attrs.des_bonus if uses_dex else attrs.fue_bonus) + level + special
        if uses_dex:
            strength = 0
        elif weapon.two_handed and attrs.fue_bonus > 0:
            strength = attrs.fue_bonus * 2
        else:
            strength = attrs.fue_bonus
        damage_mod = strength + class_damage_bonus(class_key, level, ranged=False, rules=rules)

    if dual_wield:
        attack += cls.two_weapon_penalty
    damage = weapon.damage.with_modifier(weapon.damage.modifier + damage_mod)
    return AttackProfile(attack_bonus=attack, damage=damage)


# ------------------------------------------------------- Equipo y combate
@dataclass(frozen=True)
class Loadout:
    """Equipo que lleva puesto un personaje: claves del catálogo (None = nada).

    Sin arma se pelea con los puños («pelea»). Que la clase pueda llevarlo lo comprueba
    `validate_equipment` al equiparlo; aquí solo se exige que exista y que sea combinable.
    """

    armor: str | None = None
    shield: str | None = None
    weapon: str | None = None

    def __post_init__(self):
        for value, table, what in ((self.armor, ARMORS, 'Armadura'), (self.shield, SHIELDS, 'Escudo'),
                                   (self.weapon, WEAPONS, 'Arma')):
            if value is not None and value not in table:
                raise ValueError(f'{what} desconocida: {value!r}')
        if self.shield is not None and self.weapon_def.two_handed:
            raise ValueError('Un arma a dos manos no se combina con escudo')

    @property
    def weapon_def(self) -> WeaponDef:
        return WEAPONS[self.weapon or UNARMED]


@dataclass(frozen=True)
class CombatProfile:
    armor_class: int
    attack: AttackProfile


def combat_profile(
    class_key: str, attrs: Attributes, level: int, loadout: Loadout, rules: Ruleset = AE_RULESET,
) -> CombatProfile:
    """CA, ataque y daño de un personaje con su equipo. Los calcula siempre el motor (M11)."""
    return CombatProfile(
        armor_class=equipped_armor_class(attrs, loadout.armor, loadout.shield),
        attack=attack_profile(attrs, level, class_key, loadout.weapon_def, rules=rules),
    )


# ------------------------------------------------------------- Habilidades
def skill_bonus(attrs: Attributes, class_key: str, skill_key: str, levels: Mapping[str, int]) -> int:
    """Bono total = nivel de habilidad + bono del atributo asociado + bono de clase."""
    if skill_key not in SKILLS:
        raise ValueError(f'Habilidad desconocida: {skill_key!r}')
    if class_key not in CLASSES:
        raise ValueError(f'Clase desconocida: {class_key!r}')
    return (
        levels.get(skill_key, 0)
        + attrs.bonus(SKILLS[skill_key].attribute)
        + CLASSES[class_key].skill_bonuses.get(skill_key, 0)
    )


def spend_skill_points(
    levels: Mapping[str, int], increases: Mapping[str, int], available: int,
) -> tuple[dict[str, int], int]:
    """Reparte puntos de habilidad. Devuelve (niveles nuevos, puntos gastados).

    AMBIGUO: el manual no fija un tope por habilidad; aquí no hay tope.
    """
    for key, amount in increases.items():
        if key not in SKILLS:
            raise ValueError(f'Habilidad desconocida: {key!r}')
        if amount < 0:
            raise ValueError('No se pueden quitar puntos de habilidad')
    spent = sum(increases.values())
    if spent > available:
        raise ValueError(f'Se gastan {spent} puntos y solo hay {available}')
    new = dict(levels)
    for key, amount in increases.items():
        if amount:
            new[key] = new.get(key, 0) + amount
    return new, spent


# --------------------------------------------------------------- Atributos
def spend_attribute_points(
    attrs: Attributes, increases: Mapping[str, int], available: int,
) -> tuple[Attributes, int]:
    """Reparte puntos de atributo (+1 por punto). Devuelve (atributos nuevos, puntos gastados).

    DECISIÓN DE DISEÑO: subir un atributo cambia todo lo que se calcula con él (ataque, CA,
    habilidades, maná máximo), pero no los PV máximos: los PV iniciales salen de la FUE al
    crear el héroe y cada nivel suma su propia tirada; no se recalculan hacia atrás.
    """
    for key, amount in increases.items():
        if key not in ATTRIBUTE_KEYS:
            raise ValueError(f'Atributo desconocido: {key!r}')
        if type(amount) is not int or amount < 0:
            raise ValueError('Los puntos de atributo son enteros >= 0')
    spent = sum(increases.values())
    if spent > available:
        raise ValueError(f'Se gastan {spent} puntos y solo hay {available}')
    return attrs.plus(**{k: v for k, v in increases.items() if v}), spent


# ------------------------------------------------------------------ Equipo
def validate_equipment(class_key: str, armor: str | None, shield: str | None, weapon: str | None) -> None:
    """Comprueba que la clase puede llevar ese equipo."""
    if class_key not in CLASSES:
        raise ValueError(f'Clase desconocida: {class_key!r}')
    cls = CLASSES[class_key]
    if armor is not None:
        if armor not in ARMORS:
            raise ValueError(f'Armadura desconocida: {armor!r}')
        if armor not in cls.armors:
            raise ValueError(f'{cls.name} no puede llevar armadura de {ARMORS[armor].name.lower()}')
    if shield is not None:
        if shield not in SHIELDS:
            raise ValueError(f'Escudo desconocido: {shield!r}')
        if shield not in cls.shields:
            raise ValueError(f'{cls.name} no puede llevar escudo {SHIELDS[shield].name.lower()}')
    if weapon is not None:
        if weapon not in WEAPONS:
            raise ValueError(f'Arma desconocida: {weapon!r}')
        # Un arma a dos manos no deja una mano libre para el escudo.
        if shield is not None and WEAPONS[weapon].two_handed:
            raise ValueError('Un arma a dos manos no se combina con escudo')


def equipped_armor_class(attrs: Attributes, armor: str | None, shield: str | None) -> int:
    return armor_class(
        attrs.des_bonus,
        ARMORS[armor].ac_bonus if armor else 0,
        SHIELDS[shield].ac_bonus if shield else 0,
    )
