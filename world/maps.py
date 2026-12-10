"""Qué trozo de mapa enseñar de un lugar.

Un lugar con mapa propio se ve entero, con lo que hay dentro marcado. Si no lo tiene, se
enseña el recorte del mapa de fuera alrededor de su zona registrada (o la del primer lugar
de fuera que la tenga: una habitación de la posada se ve en el recorte de la posada).
El recorte es un `viewBox` de SVG: no hace falta generar imágenes nuevas. Se calcula ya en la
proporción con que se pinta (`CROP_ASPECT`), así que la pantalla no tiene que cortar nada (F2).
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import Place

MARGIN = 0.5      # alrededor de la zona se enseña la mitad de su tamaño por cada lado
MIN_SHARE = 0.3   # y como poco este trozo del mapa, para que se vea dónde está
CROP_ASPECT = 2.4  # ancho / alto del recorte en pantalla: el de `.place-map--crop svg` en place-map.css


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
    """Caja (en píxeles) alrededor de la zona, con margen, sin salirse del mapa y, si el mapa da
    para ello, con la proporción `CROP_ASPECT`: así se ve entera la zona «aquí» (F2). Si no da
    (un mapa muy alto), la caja es la que cabe y la pantalla deja bandas, sin cortar."""
    x, y, w, h = area
    need_w = min(1.0, max(w * (1 + 2 * MARGIN), MIN_SHARE)) * width
    need_h = min(1.0, max(h * (1 + 2 * MARGIN), MIN_SHARE)) * height
    # Se agranda el lado que falta hasta la proporción de la pantalla, sin pasar del mapa.
    box_w = min(max(need_w, need_h * CROP_ASPECT), width)
    box_h = min(max(need_h, box_w / CROP_ASPECT), height)
    box_w = min(max(box_w, box_h * CROP_ASPECT), width)
    # Centrada en la zona y, si se sale, empujada hacia dentro: la zona sigue dentro entera.
    center_x, center_y = (x + w / 2) * width, (y + h / 2) * height
    box_x = min(max(center_x - box_w / 2, 0.0), width - box_w)
    box_y = min(max(center_y - box_h / 2, 0.0), height - box_h)
    return box_x, box_y, box_w, box_h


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
