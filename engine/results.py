"""Resultados explícitos que devuelve el motor. Registran los dados reales."""
from __future__ import annotations

from dataclasses import dataclass

from .dice import DiceRoll
from .state import Combatant, HeroProgress


@dataclass(frozen=True)
class CheckResult:
    roll: DiceRoll
    difficulty: int

    @property
    def total(self) -> int:
        return self.roll.total

    @property
    def success(self) -> bool:
        return self.total >= self.difficulty

    @property
    def margin(self) -> int:
        """Positivo si supera la dificultad, negativo si no la alcanza."""
        return self.total - self.difficulty


@dataclass(frozen=True)
class AttackResult:
    attacker: str
    attack_roll: DiceRoll
    target_armor_class: int
    critical: bool
    hit: bool
    damage_roll: DiceRoll | None  # None si falla o si es crítico (daño máximo)
    damage: int
    target_before: Combatant
    target_after: Combatant

    @property
    def target_down(self) -> bool:
        return self.target_after.is_down

    @property
    def target_dead(self) -> bool:
        return self.target_after.is_dead


@dataclass(frozen=True)
class CombatRoundResult:
    """Una ronda: ataque del jugador y, si el enemigo sigue en pie, su represalia."""

    player_attack: AttackResult
    enemy_attack: AttackResult | None
    player_after: Combatant
    enemy_after: Combatant

    @property
    def outcome(self) -> str:
        if self.enemy_after.is_down:
            return 'victory'
        if self.player_after.is_down:
            return 'defeat'
        return 'ongoing'


@dataclass(frozen=True)
class LevelUp:
    new_level: int
    hp_roll: DiceRoll
    hp_gained: int
    attribute_points: int  # +1 a FUE, DES o MEN a elección en niveles múltiplos de 3
    skill_points: int


@dataclass(frozen=True)
class ProgressResult:
    before: HeroProgress
    after: HeroProgress
    xp_gained: int
    level_ups: tuple[LevelUp, ...]
