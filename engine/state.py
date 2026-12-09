"""Estado inmutable que el motor recibe como entrada."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType

from .character import Attributes, Loadout, combat_profile
from .dice import DiceSpec
from .ruleset import AE_RULESET, Ruleset

HERO_DIES_AT = AE_RULESET.hero_dies_at        # −10: los personajes mueren a −10 PV (manual)
MONSTER_DIES_AT = AE_RULESET.monster_dies_at  # 0. AMBIGUO: el manual solo define la muerte de personajes


@dataclass(frozen=True)
class Combatant:
    """Participante de un combate (héroe o enemigo).

    Los PV pueden ser <= 0. Con 0 o menos queda fuera de combate («inconsciente y
    moribundo»); muere al alcanzar `dies_at`. Para personajes `dies_at` es -10;
    para monstruos se usa 0 (AMBIGUO: el manual solo define la muerte de personajes).
    """

    name: str
    hp: int
    max_hp: int
    armor_class: int
    attack_bonus: int
    damage: DiceSpec
    dies_at: int = HERO_DIES_AT

    def __post_init__(self):
        if self.max_hp < 1:
            raise ValueError('max_hp debe ser >= 1')
        if self.hp > self.max_hp:
            raise ValueError(f'hp no puede superar max_hp ({self.max_hp}); recibido {self.hp}')
        if self.dies_at > 0:
            raise ValueError('dies_at debe ser <= 0')

    @property
    def is_down(self) -> bool:
        """Fuera de combate: PV <= 0."""
        return self.hp <= 0

    @property
    def is_dead(self) -> bool:
        return self.hp <= self.dies_at

    def with_hp(self, hp: int) -> Combatant:
        """Nunca por debajo del umbral de muerte: así el registro y la base de datos coinciden."""
        return replace(self, hp=max(hp, self.dies_at))


@dataclass(frozen=True)
class HeroProgress:
    """Progresión del héroe. `xp` es el progreso dentro del nivel actual."""

    level: int
    xp: int
    hp: int
    max_hp: int

    def __post_init__(self):
        if self.level < 1:
            raise ValueError('level debe ser >= 1')
        if self.xp < 0:
            raise ValueError('xp no puede ser negativa')
        if self.max_hp < 1 or self.hp > self.max_hp:
            raise ValueError('max_hp debe ser >= 1 y hp no puede superarlo')


@dataclass(frozen=True)
class HeroState:
    """Todo lo que el motor necesita saber del héroe para resolver una acción.

    Guarda los datos de origen (atributos, nivel, equipo, PV); la CA, el ataque y el daño los
    deriva el motor (`combatant`), así no pueden desincronizarse del equipo o los atributos.
    `initiative` es su iniciativa en el combate en curso (None = fuera de combate).
    """

    name: str
    class_key: str
    level: int
    xp: int
    attrs: Attributes
    skills: Mapping[str, int]
    hp: int
    max_hp: int
    loadout: Loadout = Loadout()
    mp: int = 0
    max_mp: int = 0
    initiative: int | None = None

    def __post_init__(self):
        if self.level < 1:
            raise ValueError('level debe ser >= 1')
        if self.xp < 0:
            raise ValueError('xp no puede ser negativa')
        if self.max_hp < 1 or self.hp > self.max_hp:
            raise ValueError(f'PV fuera de rango: {self.hp}/{self.max_hp}')
        if self.max_mp < 0 or not 0 <= self.mp <= self.max_mp:
            raise ValueError(f'maná fuera de rango: {self.mp}/{self.max_mp}')
        if not isinstance(self.loadout, Loadout):
            raise ValueError('loadout debe ser un Loadout')
        if self.initiative is not None and type(self.initiative) is not int:
            raise ValueError('initiative debe ser un entero o None')
        if any(not isinstance(v, int) or v < 0 for v in self.skills.values()):
            raise ValueError('los niveles de habilidad deben ser enteros >= 0')
        # Copia de solo lectura: cambiar el diccionario original no altera este estado.
        object.__setattr__(self, 'skills', MappingProxyType(dict(self.skills)))

    def combatant_for(self, rules: Ruleset = AE_RULESET) -> Combatant:
        """El héroe como participante de combate, con CA y ataque calculados por el motor."""
        profile = combat_profile(self.class_key, self.attrs, self.level, self.loadout, rules)
        return Combatant(
            name=self.name, hp=self.hp, max_hp=self.max_hp, armor_class=profile.armor_class,
            attack_bonus=profile.attack.attack_bonus, damage=profile.attack.damage, dies_at=rules.hero_dies_at,
        )

    @property
    def combatant(self) -> Combatant:
        return self.combatant_for(AE_RULESET)

    @property
    def progress(self) -> HeroProgress:
        return HeroProgress(self.level, self.xp, self.hp, self.max_hp)


@dataclass(frozen=True)
class FoeState:
    """Enemigo presente en la escena. `ref` es el identificador visible para el intérprete.

    `initiative` es su iniciativa en el combate en curso (None = aún no la ha tirado).
    """

    ref: str
    combatant: Combatant
    xp_reward: int
    initiative_bonus: int = 0
    initiative: int | None = None

    def __post_init__(self):
        if self.initiative is not None and type(self.initiative) is not int:
            raise ValueError('initiative debe ser un entero o None')

    @classmethod
    def monster(cls, ref: str, *, name: str, hp: int, max_hp: int, armor_class: int, attack_bonus: int,
                damage: DiceSpec, xp_reward: int, initiative_bonus: int = 0, initiative: int | None = None,
                rules: Ruleset = AE_RULESET) -> FoeState:
        """Enemigo con las reglas de los monstruos (mueren a `rules.monster_dies_at`)."""
        combatant = Combatant(name=name, hp=hp, max_hp=max_hp, armor_class=armor_class,
                              attack_bonus=attack_bonus, damage=damage, dies_at=rules.monster_dies_at)
        return cls(ref=ref, combatant=combatant, xp_reward=xp_reward, initiative_bonus=initiative_bonus,
                   initiative=initiative)
