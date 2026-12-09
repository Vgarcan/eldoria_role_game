"""Monstruos. Solo datos mecánicos (sin descripciones narrativas)."""
from __future__ import annotations

from dataclasses import dataclass

from .dice import DiceSpec


@dataclass(frozen=True)
class MonsterDef:
    key: str
    name: str
    hp: int
    armor_class: int
    attack_bonus: int
    damage: DiceSpec
    xp_reward: int


# DECISIÓN DE DISEÑO PROVISIONAL: la recompensa de PX por monstruo no aparece en el manual
# (el progreso se define por PX necesarios = 10 × nivel). Se fija aquí; ajustar al diseñar
# encuentros. Las estadísticas del lobo son las del bestiario del manual.
MONSTERS = {m.key: m for m in (
    MonsterDef('lobo', 'Lobo', 13, 14, 3, DiceSpec.parse('1d6+1'), xp_reward=3),
)}
