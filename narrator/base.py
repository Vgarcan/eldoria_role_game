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
    # Últimas acciones escritas, de la más antigua a la más reciente: (texto del jugador, intención
    # que salió). Para entender «otra vez» o la respuesta a una aclaración («al segundo»).
    recent: tuple[tuple[str, dict], ...] = ()


@dataclass(frozen=True)
class SceneContext:
    """Lo que el héroe tiene delante. Solo contenido que escribió el autor del mundo y estado de la
    partida: nada inventado ni nada que el héroe no pueda ver."""

    place: str = ''                  # dónde está: «La posada del Roble»
    inside: str = ''                 # el lugar de fuera: «Villa del Roble»
    description: str = ''            # la descripción del lugar, tal como la escribió el autor
    exits: tuple[str, ...] = ()      # lugares a los que se puede ir desde aquí
    shops: tuple[str, ...] = ()      # comerciantes de aquí
    foes: tuple[str, ...] = ()       # enemigos a la vista, con su número («Lobo 2»)
    # Últimos turnos, del más antiguo al más reciente: (lo que hizo el jugador, lo que se contó).
    recent: tuple[tuple[str, str], ...] = ()

    def known_text(self) -> str:
        """Lo que la escena da por cierto: sus cifras («3 mesas») no son inventadas. Lo contado en
        turnos anteriores no cuenta: repetir «7 de daño» sería contar otra vez un daño ya hecho."""
        return ' '.join((self.place, self.inside, self.description, *self.exits, *self.shops, *self.foes))


@dataclass(frozen=True)
class NarrationContext:
    """Resultado ya confirmado que hay que contar."""

    hero_name: str
    player_text: str
    intent: dict
    events: tuple[dict, ...]
    language: str = 'es'  # idioma del jugador: el de la narración ('es' | 'en')
    scene: SceneContext = SceneContext()  # dónde está y qué acaba de pasar (después del turno)


class GameMaster(Protocol):
    def interpret(self, context: InterpretContext, text: str) -> dict:
        """Devuelve una intención en bruto (se valida después con el esquema del motor)."""

    def narrate(self, context: NarrationContext) -> str:
        """Devuelve el texto narrativo de un resultado confirmado."""
