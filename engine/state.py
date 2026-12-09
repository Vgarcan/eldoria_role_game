"""Estado inmutable que el motor recibe como entrada."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

from .character import Attributes
from .dice import DiceSpec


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
    dies_at: int = -10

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
        return replace(self, hp=hp)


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

    @property
    def progress(self) -> HeroProgress:
        return HeroProgress(self.level, self.xp, self.combatant.hp, self.combatant.max_hp)


@dataclass(frozen=True)
class FoeState:
    """Enemigo presente en la escena. `ref` es el identificador visible para el intérprete."""

    ref: str
    combatant: Combatant
    xp_reward: int
