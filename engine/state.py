"""Estado inmutable que el motor recibe como entrada."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType

from .character import Attributes
from .dice import DiceSpec

HERO_DIES_AT = -10   # los personajes mueren a −10 PV (manual)
MONSTER_DIES_AT = 0  # AMBIGUO: el manual solo define la muerte de personajes; los monstruos mueren a 0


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
    """Todo lo que el motor necesita saber del héroe para resolver una acción."""

    name: str
    class_key: str
    level: int
    xp: int
    attrs: Attributes
    skills: Mapping[str, int]
    combatant: Combatant
    mp: int = 0
    max_mp: int = 0

    def __post_init__(self):
        if self.level < 1:
            raise ValueError('level debe ser >= 1')
        if self.xp < 0:
            raise ValueError('xp no puede ser negativa')
        if self.max_mp < 0 or not 0 <= self.mp <= self.max_mp:
            raise ValueError(f'maná fuera de rango: {self.mp}/{self.max_mp}')
        if any(not isinstance(v, int) or v < 0 for v in self.skills.values()):
            raise ValueError('los niveles de habilidad deben ser enteros >= 0')
        # Copia de solo lectura: cambiar el diccionario original no altera este estado.
        object.__setattr__(self, 'skills', MappingProxyType(dict(self.skills)))

    @property
    def progress(self) -> HeroProgress:
        return HeroProgress(self.level, self.xp, self.combatant.hp, self.combatant.max_hp)


@dataclass(frozen=True)
class FoeState:
    """Enemigo presente en la escena. `ref` es el identificador visible para el intérprete."""

    ref: str
    combatant: Combatant
    xp_reward: int

    @classmethod
    def monster(cls, ref: str, *, name: str, hp: int, max_hp: int, armor_class: int, attack_bonus: int,
                damage: DiceSpec, xp_reward: int) -> FoeState:
        """Enemigo con las reglas de los monstruos (mueren a MONSTER_DIES_AT)."""
        combatant = Combatant(name=name, hp=hp, max_hp=max_hp, armor_class=armor_class,
                              attack_bonus=attack_bonus, damage=damage, dies_at=MONSTER_DIES_AT)
        return cls(ref=ref, combatant=combatant, xp_reward=xp_reward)
