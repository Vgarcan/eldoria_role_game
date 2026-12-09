"""Contrato del Maestro de Juego y contextos que recibe."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class GameMasterError(Exception):
    """El modelo no respondió o respondió algo inutilizable."""


class GameMasterUnavailable(GameMasterError):
    """El servicio del modelo no responde (red caída, tiempo agotado, error HTTP).

    Distinto de una respuesta inválida: al jugador no se le pide que reformule, se le dice que
    lo intente de nuevo más tarde.
    """


@dataclass(frozen=True)
class VisibleFoe:
    ref: str
    name: str


@dataclass(frozen=True)
class InterpretContext:
    """Contexto autorizado para interpretar: nada del conocimiento oculto del mundo."""

    hero_name: str
    foes: tuple[VisibleFoe, ...]
    skills: tuple[tuple[str, str], ...]  # (clave, nombre) de las habilidades disponibles
    language: str = 'es'  # idioma del jugador: el de las aclaraciones ('es' | 'en')


@dataclass(frozen=True)
class NarrationContext:
    """Resultado ya confirmado que hay que contar."""

    hero_name: str
    player_text: str
    intent: dict
    events: tuple[dict, ...]
    language: str = 'es'  # idioma del jugador: el de la narración ('es' | 'en')


class GameMaster(Protocol):
    def interpret(self, context: InterpretContext, text: str) -> dict:
        """Devuelve una intención en bruto (se valida después con el esquema del motor)."""

    def narrate(self, context: NarrationContext) -> str:
        """Devuelve el texto narrativo de un resultado confirmado."""
