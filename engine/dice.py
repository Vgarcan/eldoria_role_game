"""Dados: especificación, tirada y fuentes de aleatoriedad inyectables."""
from __future__ import annotations

import random
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

MAX_DICE = 100
MAX_SIDES = 1000

_SPEC_RE = re.compile(r'^\s*(\d+)\s*d\s*(\d+)\s*(?:([+-])\s*(\d+))?\s*$', re.IGNORECASE)


class DiceError(ValueError):
    """Especificación o resultado de dado inválido."""


@dataclass(frozen=True)
class DiceSpec:
    """`count` dados de `sides` caras más un modificador fijo. Ej.: 2d10+3."""

    count: int
    sides: int
    modifier: int = 0

    def __post_init__(self):
        if not 1 <= self.count <= MAX_DICE:
            raise DiceError(f'Número de dados fuera de rango (1-{MAX_DICE}): {self.count}')
        if not 2 <= self.sides <= MAX_SIDES:
            raise DiceError(f'Caras fuera de rango (2-{MAX_SIDES}): {self.sides}')

    @classmethod
    def parse(cls, text: str) -> DiceSpec:
        match = _SPEC_RE.match(text)
        if not match:
            raise DiceError(f'Notación de dados inválida: {text!r}')
        count, sides, sign, modifier = match.groups()
        value = int(modifier) if modifier else 0
        return cls(int(count), int(sides), -value if sign == '-' else value)

    def with_modifier(self, modifier: int) -> DiceSpec:
        return DiceSpec(self.count, self.sides, modifier)

    @property
    def minimum(self) -> int:
        return self.count + self.modifier

    @property
    def maximum(self) -> int:
        return self.count * self.sides + self.modifier

    def __str__(self) -> str:
        text = f'{self.count}d{self.sides}'
        if self.modifier:
            text += f'{self.modifier:+d}'
        return text


@dataclass(frozen=True)
class DiceRoll:
    """Resultado de una tirada: los valores reales de cada dado y su total."""

    spec: DiceSpec
    rolls: tuple[int, ...]

    def __post_init__(self):
        if len(self.rolls) != self.spec.count:
            raise DiceError(f'{self.spec} requiere {self.spec.count} dados, hay {len(self.rolls)}')
        for value in self.rolls:
            if not 1 <= value <= self.spec.sides:
                raise DiceError(f'Valor {value} imposible en un d{self.spec.sides}')

    @property
    def total(self) -> int:
        return sum(self.rolls) + self.spec.modifier

    def describe(self) -> str:
        """Texto para el jugador y el registro: `2d10 (4+7) +3 = 14`."""
        dice = '+'.join(str(v) for v in self.rolls)
        modifier = f' {self.spec.modifier:+d}' if self.spec.modifier else ''
        return f'{self.spec.count}d{self.spec.sides} ({dice}){modifier} = {self.total}'


class DiceRoller(Protocol):
    """Fuente de dados. El motor solo depende de esta interfaz."""

    def roll(self, spec: DiceSpec) -> DiceRoll: ...


class RandomDice:
    """Dados aleatorios. Pasar un `random.Random` con semilla para reproducir tiradas."""

    def __init__(self, rng: random.Random | None = None):
        self._rng = rng or random.Random()

    def roll(self, spec: DiceSpec) -> DiceRoll:
        return DiceRoll(spec, tuple(self._rng.randint(1, spec.sides) for _ in range(spec.count)))


class FixedDice:
    """Dados predeterminados para pruebas: entrega los valores de cada dado en orden."""

    def __init__(self, values: Iterable[int]):
        self._values = list(values)
        self._index = 0

    @property
    def remaining(self) -> int:
        return len(self._values) - self._index

    def roll(self, spec: DiceSpec) -> DiceRoll:
        if self.remaining < spec.count:
            raise DiceError(f'FixedDice agotado: {spec} necesita {spec.count}, quedan {self.remaining}')
        taken = tuple(self._values[self._index:self._index + spec.count])
        self._index += spec.count
        return DiceRoll(spec, taken)
