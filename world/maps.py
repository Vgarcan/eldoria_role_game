"""Qué trozo de mapa enseñar de un lugar.

Un lugar con mapa propio se ve entero, con lo que hay dentro marcado. Si no lo tiene, se
enseña el recorte del mapa de fuera alrededor de su zona registrada (o la del primer lugar
de fuera que la tenga: una habitación de la posada se ve en el recorte de la posada).
El recorte es un `viewBox` de SVG: no hace falta generar imágenes nuevas.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import Place

MARGIN = 0.5      # alrededor de la zona se enseña la mitad de su tamaño por cada lado
MIN_SHARE = 0.3   # y como poco este trozo del mapa, para que se vea dónde está


@dataclass(frozen=True)
class Marker:
    place: Place
    x: float
    y: float
    width: float
    height: float
    here: bool = False


@dataclass(frozen=True)
class MapView:
    """Mapa (imagen completa), parte que se enseña (en píxeles) y zonas marcadas."""

    owner: Place          # el lugar cuyo mapa es
    url: str
    width: int
    height: int
    box: tuple[float, float, float, float]
    markers: tuple[Marker, ...]

    @property
    def viewbox(self) -> str:
        return ' '.join(f'{v:.1f}' for v in self.box)

    @property
    def is_crop(self) -> bool:
        return self.box != (0, 0, self.width, self.height)


def _marker(place: Place, width: int, height: int, here: bool = False) -> Marker:
    x, y, w, h = place.area
    return Marker(place, x * width, y * height, w * width, h * height, here)


def _crop(area: tuple[float, float, float, float], width: int, height: int) -> tuple[float, float, float, float]:
    """Caja alrededor de la zona, con margen, sin salirse del mapa."""
    x, y, w, h = area

    def span(start: float, size: float, total: int) -> tuple[float, float]:
        length = min(1.0, max(size * (1 + 2 * MARGIN), MIN_SHARE))
        begin = min(max(start + size / 2 - length / 2, 0.0), 1.0 - length)
        return begin * total, length * total

    bx, bw = span(x, w, width)
    by, bh = span(y, h, height)
    return bx, by, bw, bh


def map_view(place: Place | None) -> MapView | None:
    if place is None:
        return None
    if place.map is not None and place.map.width and place.map.height:
        asset = place.map
        markers = tuple(_marker(child, asset.width, asset.height)
                        for child in place.children.all() if child.has_area)
        return MapView(place, asset.file.url, asset.width, asset.height,
                       (0, 0, asset.width, asset.height), markers)
    for node in (place, *place.ancestors()):
        outer = node.parent
        if node.has_area and outer is not None and outer.map is not None and outer.map.width:
            asset = outer.map
            return MapView(outer, asset.file.url, asset.width, asset.height,
                           _crop(node.area, asset.width, asset.height),
                           (_marker(node, asset.width, asset.height, here=True),))
    return None
