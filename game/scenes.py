"""Recursos visuales de cada escenario (solo presentación, sin trasfondo narrativo).

`Campaign.scenario` elige la entrada; un escenario desconocido usa el inicial.
Las rutas son relativas a `static/`.
"""
from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class Scene:
    key: str
    name: str
    image: str      # ilustración principal del chat
    map: str        # mapa del panel «Mundo»
    exterior: str   # vista exterior


SCENES = {s.key: s for s in (
    Scene('villa_del_roble', _('Villa del Roble'),
          image='imgs/scenes/taberna.webp',
          map='imgs/scenes/mapa-villa-del-roble.webp',
          exterior='imgs/scenes/exterior.webp'),
)}

DEFAULT_SCENE = 'villa_del_roble'


def scene_for(scenario: str) -> Scene:
    return SCENES.get(scenario, SCENES[DEFAULT_SCENE])
