"""Mapas e ilustraciones de la demo, dibujados con Pillow: la península con sus cuatro reinos, el mapa
de cada reino (la misma península, más cerca), los planos de tres ciudades y el de un castillo, y
unas ilustraciones sencillas (paisajes e interiores) para los lugares.

Todo sale de los datos de `content.py` (costa, fronteras, ríos, montañas, bosques, caminos, dónde
está cada lugar y la zona de cada edificio), así que el dibujo y las zonas que se guardan en la base
de datos coinciden. Es determinista: la misma semilla da la misma imagen. Sin textos: los nombres
los pone el juego encima, en el idioma de cada jugador.

Coordenadas: las de la península van de 0 a 1 en cada eje (el mapa entero mide 1600 x 1000 px).
Un mapa de reino es una «vista» cuadrada en esas unidades (`View`), que en píxeles sale con la misma
proporción 1,6:1. Se dibuja al doble de tamaño y se reduce, para que los bordes salgan suaves.
Cada función devuelve los bytes de un PNG; el comando los guarda como WebP (world/images.py).
"""
from __future__ import annotations

import io
import math
import random
import zlib
from dataclasses import dataclass
from functools import cache
from itertools import pairwise

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import content as C

SIZE = (1600, 1000)        # mapas; las pruebas lo reducen para ir rápido
ILLUSTRATION_SIZE = (1200, 675)
SUPERSAMPLE = 2

# Paleta: pergamino y tinta, como el resto del juego.
PAPER = (236, 224, 192)
PAPER_DARK = (214, 196, 154)
INK = (74, 52, 30)
INK_SOFT = (128, 98, 62)
SEA = (150, 178, 186)
SEA_LIGHT = (184, 205, 206)
SEA_LINE = (122, 152, 162)
RIVER = (96, 134, 160)
ROAD = (142, 92, 48)
BORDER = (140, 48, 36)
FOREST = (84, 112, 66)
FOREST_DARK = (56, 80, 46)
MOUNTAIN = (150, 130, 104)
SNOW = (240, 236, 226)
ROOF = (168, 92, 64)
ROOF_KEY = (122, 58, 44)
STONE = (170, 160, 140)
GOLD = (184, 137, 58)
KINGDOM_TINTS = {'norte': (206, 206, 200), 'oeste': (200, 214, 178), 'este': (198, 212, 206), 'sur': (228, 208, 160)}


def stable_seed(*parts) -> int:
    """Semilla que no cambia entre ejecuciones (el `hash` de Python sí cambia)."""
    return C.SEED + zlib.crc32('|'.join(map(str, parts)).encode())


@dataclass(frozen=True)
class View:
    """Rectángulo de la península (en sus unidades) que ocupa un mapa."""
    x: float
    y: float
    w: float
    h: float

    def zone(self, x: float, y: float, w: float, h: float) -> tuple[float, float, float, float]:
        """Una zona de `w` x `h` (fracciones de este mapa) alrededor de (x, y), siempre dentro."""
        zx = min(max((x - self.x) / self.w - w / 2, 0.0), 1 - w)
        zy = min(max((y - self.y) / self.h - h / 2, 0.0), 1 - h)
        return round(zx, 4), round(zy, 4), w, h


PENINSULA = View(0.0, 0.0, 1.0, 1.0)


def kingdom_view(key: str) -> View:
    x, y, side = C.KINGDOM_VIEWS[key]
    return View(x, y, side, side)


# --- Utilidades --------------------------------------------------------------------------------

class Canvas:
    """Un lienzo al doble de tamaño con su transformación de unidades de la península a píxeles."""

    def __init__(self, view: View = PENINSULA, size=None, background=SEA, zoom: float | None = None):
        self.size = size or SIZE
        self.view = view
        self.W, self.H = self.size[0] * SUPERSAMPLE, self.size[1] * SUPERSAMPLE
        self.image = Image.new('RGB', (self.W, self.H), background)
        self.draw = ImageDraw.Draw(self.image)
        # Escala de los símbolos: crecen un poco al acercarse, sin pasarse.
        self.zoom = zoom if zoom is not None else min(1 / view.w, 2.2)
        self.px = self.W / 1600  # 1 px «de diseño» en este lienzo

    def p(self, x: float, y: float) -> tuple[float, float]:
        v = self.view
        return (x - v.x) / v.w * self.W, (y - v.y) / v.h * self.H

    def pts(self, points) -> list[tuple[float, float]]:
        return [self.p(x, y) for x, y in points]

    def s(self, design_px: float) -> float:
        """Medida de un símbolo, en píxeles de este lienzo."""
        return design_px * self.px * self.zoom

    def w(self, design_px: float) -> int:
        """Grosor de línea: entero y como poco 1."""
        return max(1, round(self.s(design_px)))

    def finish(self, grain: float = 0.25) -> bytes:
        image = self.image.resize(self.size, Image.Resampling.LANCZOS)
        if grain:
            noise = Image.effect_noise(self.size, 22).convert('RGB').point(lambda v: 150 + v // 2)
            image = Image.blend(image, ImageChops.multiply(image, noise), grain)
        out = io.BytesIO()
        image.save(out, format='PNG')
        return out.getvalue()


def roughen(points, rng: random.Random, depth: int = 4, amount: float = 0.22, closed: bool = True):
    """Desplaza el punto medio de cada tramo, varias veces: una costa o una frontera natural.
    Con `closed=False` los extremos no se mueven (así encajan las fronteras entre sí)."""
    result = list(points)
    for _ in range(depth):
        nxt = []
        pairs = zip(result, result[1:] + result[:1], strict=True) if closed else pairwise(result)
        for (x1, y1), (x2, y2) in pairs:
            length = math.hypot(x2 - x1, y2 - y1) or 1e-9
            offset = (rng.random() - 0.5) * length * amount
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            nx, ny = -(y2 - y1) / length, (x2 - x1) / length
            nxt += [(x1, y1), (mx + nx * offset, my + ny * offset)]
        if not closed:
            nxt.append(result[-1])
        result = nxt
    return result


def dashed(draw: ImageDraw.ImageDraw, points, fill, width: int, dash: float, gap: float):
    """Línea discontinua a lo largo de una polilínea. El ritmo sigue de un tramo al siguiente: si
    no, una línea de tramos cortos (las que salen de `roughen`) parecería continua."""
    drawing, left = True, dash  # en un trazo o en un hueco, y cuánto le queda
    for (x1, y1), (x2, y2) in pairwise(points):
        length = math.hypot(x2 - x1, y2 - y1)
        if not length:
            continue
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        t = 0.0
        while length - t > 1e-6:  # cada vuelta acaba el tramo o el trazo (o hueco): siempre avanza
            step = min(left, length - t)
            if drawing:
                draw.line([(x1 + ux * t, y1 + uy * t), (x1 + ux * (t + step), y1 + uy * (t + step))],
                          fill=fill, width=width)
            t += step
            left -= step
            if left <= 1e-6:
                drawing = not drawing
                left = dash if drawing else gap


def frame(canvas: Canvas):
    d, W, H, k = canvas.draw, canvas.W, canvas.H, canvas.px
    d.rectangle([6 * k, 6 * k, W - 6 * k, H - 6 * k], outline=INK, width=round(5 * k))
    d.rectangle([16 * k, 16 * k, W - 16 * k, H - 16 * k], outline=INK_SOFT, width=round(2 * k))


def compass(canvas: Canvas, cx: float, cy: float, r: float):
    d = canvas.draw
    for angle, length, color in ((0, 1, INK), (90, 0.55, INK_SOFT), (180, 1, INK_SOFT), (270, 0.55, INK_SOFT)):
        a = math.radians(angle - 90)
        tip = (cx + math.cos(a) * r * length, cy + math.sin(a) * r * length)
        side1 = (cx + math.cos(a + math.pi / 2) * r * 0.16, cy + math.sin(a + math.pi / 2) * r * 0.16)
        side2 = (cx + math.cos(a - math.pi / 2) * r * 0.16, cy + math.sin(a - math.pi / 2) * r * 0.16)
        d.polygon([tip, side1, (cx, cy), side2], fill=color)
    d.ellipse([cx - r * 0.12, cy - r * 0.12, cx + r * 0.12, cy + r * 0.12], fill=GOLD, outline=INK)
    d.ellipse([cx - r * 1.08, cy - r * 1.08, cx + r * 1.08, cy + r * 1.08], outline=INK_SOFT,
              width=max(1, round(r * 0.03)))


def tree(d: ImageDraw.ImageDraw, cx: float, cy: float, t: float, line: int):
    d.line([(cx, cy), (cx, cy + t * 1.3)], fill=INK_SOFT, width=line)
    d.ellipse([cx - t, cy - t, cx + t, cy + t * 0.7], fill=FOREST, outline=FOREST_DARK, width=line)


# --- La península y sus reinos ------------------------------------------------------------------

@cache
def coastline() -> tuple[tuple[float, float], ...]:
    return tuple(roughen(C.COAST, random.Random(C.SEED), depth=5, amount=0.18))


@cache
def borders() -> dict[str, tuple[tuple[float, float], ...]]:
    return {key: tuple(roughen(line, random.Random(stable_seed('border', key)), depth=3, amount=0.2,
                               closed=False))
            for key, line in C.BORDER_LINES.items()}


def kingdom_shapes() -> dict[str, list[tuple[float, float]]]:
    """El polígono de cada reino, hecho con los tramos de frontera (y cerrado fuera del mapa)."""
    b = borders()
    nl, nr, we, sl, sr = (list(b[k]) for k in ('nl', 'nr', 'we', 'sl', 'sr'))
    return {
        'norte': [(-0.2, -1.2), (1.2, -1.2), *nr[::-1], *nl[::-1]],
        'oeste': [*nl, *we, *sl[::-1]],
        'este': [*nr, (1.2, sr[-1][1]), *sr[::-1], *we[::-1]],
        'sur': [*sl, *sr, (1.2, 1.2), (-0.2, 1.2)],
    }


def region_map(view: View = PENINSULA, focus: str | None = None, size=None) -> bytes:
    """La península (o un reino, con `focus`): costa, reinos, ríos, montañas, bosques, caminos y
    los lugares de `C.MARKERS`. En el mapa de un reino, los vecinos salen apagados."""
    canvas = Canvas(view, size)
    d, rng = canvas.draw, random.Random(stable_seed('sea', focus))
    coast = canvas.pts(coastline())

    # Mar: líneas de oleaje sueltas y una franja más clara junto a la costa.
    for _ in range(int(260 * canvas.zoom)):
        x, y = rng.uniform(0, canvas.W), rng.uniform(0, canvas.H)
        w = canvas.s(rng.uniform(14, 30))
        d.arc([x - w, y - w / 3, x + w, y + w / 3], 200, 340, fill=SEA_LINE, width=canvas.w(1.4))
    d.line(coast + coast[:1], fill=SEA_LIGHT, width=canvas.w(16), joint='curve')

    # Tierra: cada reino con su tono, recortado por la costa.
    land_mask = Image.new('L', (canvas.W, canvas.H), 0)
    ImageDraw.Draw(land_mask).polygon(coast, fill=255)
    land = Image.new('RGB', (canvas.W, canvas.H), PAPER)
    land_draw = ImageDraw.Draw(land)
    for key, polygon in kingdom_shapes().items():
        tint = KINGDOM_TINTS[key]
        if focus and key != focus:
            tint = tuple((c + p * 2) // 3 for c, p in zip(tint, PAPER_DARK, strict=True))
        land_draw.polygon(canvas.pts(polygon), fill=tint)
    canvas.image.paste(land, (0, 0), land_mask)

    # Ríos, de la montaña al mar.
    for index, river in enumerate(C.RIVERS):
        line = canvas.pts(roughen(river, random.Random(stable_seed('river', index)), depth=3, amount=0.3,
                                  closed=False))
        d.line(line, fill=RIVER, width=canvas.w(5), joint='curve')

    # Fronteras, solo sobre tierra.
    border_mask = Image.new('L', (canvas.W, canvas.H), 0)
    for line in borders().values():
        dashed(ImageDraw.Draw(border_mask), canvas.pts(line), 255, canvas.w(3.2), canvas.s(16), canvas.s(9))
    canvas.image.paste(Image.new('RGB', (canvas.W, canvas.H), BORDER), (0, 0),
                       ImageChops.multiply(border_mask, land_mask))

    # Montañas y bosques.
    for x, y, size_ in C.MOUNTAINS:
        cx, cy = canvas.p(x, y)
        h = canvas.s(26 * size_)
        d.polygon([(cx - h * 0.8, cy + h * 0.5), (cx, cy - h * 0.6), (cx + h * 0.8, cy + h * 0.5)],
                  fill=MOUNTAIN, outline=INK, width=canvas.w(1.6))
        d.polygon([(cx, cy - h * 0.6), (cx + h * 0.8, cy + h * 0.5), (cx + h * 0.15, cy + h * 0.5)], fill=INK_SOFT)
        d.polygon([(cx - h * 0.22, cy - h * 0.25), (cx, cy - h * 0.6), (cx + h * 0.22, cy - h * 0.25)], fill=SNOW)
    for x, y, radius, count in C.FORESTS:
        frng = random.Random(stable_seed('forest', x, y))
        for _ in range(count):
            a, r = frng.uniform(0, math.tau), radius * math.sqrt(frng.random())
            cx, cy = canvas.p(x + math.cos(a) * r, y + math.sin(a) * r * 1.6)
            tree(d, cx, cy, canvas.s(frng.uniform(6, 9)), canvas.w(1.3))

    # Costa por encima de todo lo de tierra.
    d.line(coast + coast[:1], fill=INK, width=canvas.w(3), joint='curve')

    # Caminos entre lugares (los mismos que en la base de datos).
    for a, b in C.ROADS:
        line = canvas.pts(roughen([C.MARKERS[a][0], C.MARKERS[b][0]], random.Random(stable_seed('road', a, b)),
                                  depth=3, amount=0.25, closed=False))
        dashed(d, line, ROAD, canvas.w(2.6), canvas.s(9), canvas.s(6))

    # Lugares: ciudades con muralla, aldeas y zonas salvajes.
    for (x, y), kind in C.MARKERS.values():
        cx, cy = canvas.p(x, y)
        if kind == 'city':
            r = canvas.s(11)
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=ROOF, outline=INK, width=canvas.w(2.4))
            d.ellipse([cx - r * 0.45, cy - r * 0.45, cx + r * 0.45, cy + r * 0.45], fill=GOLD)
        elif kind == 'village':
            r = canvas.s(7)
            d.rectangle([cx - r, cy - r, cx + r, cy + r], fill=ROOF, outline=INK, width=canvas.w(2))
        else:
            r = canvas.s(8)
            d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=PAPER, outline=INK,
                      width=canvas.w(2))

    if focus is None:
        compass(canvas, canvas.W * 0.9, canvas.H * 0.84, canvas.s(54))
    frame(canvas)
    return canvas.finish()


# --- Planos de ciudad ----------------------------------------------------------------------------

def _building(canvas: Canvas, box, style: str, rng: random.Random):
    """Un edificio que es un lugar del juego, en su zona: más grande y con borde dorado."""
    d, s, w = canvas.draw, canvas.s, canvas.w
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if style == 'docks':  # pantalanes de madera que entran en el agua, con barcas
        for i in range(4):
            y = y0 + (y1 - y0) * (i + 0.5) / 4
            d.rectangle([x0, y - s(9), x1 + s(40), y + s(9)], fill=ROOF, outline=INK, width=w(2))
            bx = x1 + s(20) + rng.uniform(0, s(30))
            d.ellipse([bx - s(26), y + s(14), bx + s(26), y + s(34)], fill=INK_SOFT, outline=INK, width=w(2))
        d.rectangle(box, outline=GOLD, width=w(4))
        return
    if style == 'market':  # puestos de lona de colores
        d.rectangle(box, fill=PAPER_DARK, outline=GOLD, width=w(5))
        colors = [(180, 70, 60), (70, 110, 150), (200, 160, 70), (90, 130, 80)]
        for i in range(3):
            for j in range(3):
                px = x0 + (x1 - x0) * (i + 0.5) / 3
                py = y0 + (y1 - y0) * (j + 0.5) / 3
                d.rectangle([px - s(16), py - s(12), px + s(16), py + s(12)], fill=rng.choice(colors),
                            outline=INK, width=w(1.5))
        return
    if style == 'tower':  # faro: torre redonda con su luz
        r = min(x1 - x0, y1 - y0) * 0.38
        d.ellipse([cx - r * 1.6, cy - r * 1.6, cx + r * 1.6, cy + r * 1.6], fill=(246, 230, 170))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=SNOW, outline=INK, width=w(4))
        d.ellipse([cx - r * 0.4, cy - r * 0.4, cx + r * 0.4, cy + r * 0.4], fill=GOLD, outline=INK, width=w(2))
        return
    if style == 'castle':  # muros con torres en las esquinas y un torreón
        d.rectangle(box, fill=STONE, outline=INK, width=w(6))
        r = s(22)
        for x, y in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
            d.ellipse([x - r, y - r, x + r, y + r], fill=MOUNTAIN, outline=INK, width=w(4))
        d.rectangle([cx - s(40), cy - s(34), cx + s(40), cy + s(34)], fill=ROOF_KEY, outline=GOLD, width=w(5))
        return
    if style == 'temple':  # nave con ábside
        d.rectangle([x0, y0 + (y1 - y0) * 0.25, x1, y1], fill=STONE, outline=GOLD, width=w(5))
        d.ellipse([x0, y0, x1, y0 + (y1 - y0) * 0.5], fill=STONE, outline=GOLD, width=w(5))
        d.rectangle([x0 + w(5), y0 + (y1 - y0) * 0.25, x1 - w(5), y0 + (y1 - y0) * 0.5], fill=STONE)
        d.line([cx, y0 + (y1 - y0) * 0.45, cx, y1 - s(20)], fill=GOLD, width=w(4))
        d.line([cx - s(16), y0 + (y1 - y0) * 0.6, cx + s(16), y0 + (y1 - y0) * 0.6], fill=GOLD, width=w(4))
        return
    d.rectangle(box, fill=ROOF_KEY, outline=GOLD, width=w(5))  # casa, taberna, forja
    d.line([x0, y0, x1, y1], fill=ROOF, width=w(3))
    d.line([x0, y1, x1, y0], fill=ROOF, width=w(3))
    if style == 'forge':
        r = s(12)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(220, 120, 50), outline=INK, width=w(2))


def town_map(slug: str, size=None) -> bytes:
    """Plano de una ciudad (`C.TOWNS[slug]`): muralla, calles, río o mar, casas y, más grandes y
    con borde dorado, los edificios que son lugares del juego, en la zona que tienen guardada."""
    spec = C.TOWNS[slug]
    canvas = Canvas(PENINSULA, size, background=PAPER, zoom=1.0)
    d, rng, s, w = canvas.draw, random.Random(stable_seed('town', slug)), canvas.s, canvas.w
    W, H = canvas.W, canvas.H

    def p(x, y):
        return x * W, y * H

    blocked = Image.new('L', (W, H), 0)  # donde no van casas
    blocked_draw = ImageDraw.Draw(blocked)
    if spec.get('rocks'):  # ciudad de montaña: peñas alrededor
        for _ in range(60):
            x, y, r = rng.uniform(0, W), rng.uniform(0, H), s(rng.uniform(14, 34))
            d.polygon([(x - r, y + r * 0.6), (x - r * 0.3, y - r * 0.7), (x + r * 0.5, y - r * 0.4),
                       (x + r, y + r * 0.6)], fill=STONE, outline=INK_SOFT, width=w(2))
    if spec.get('sea'):
        sea = [p(x, y) for x, y in roughen(spec['sea'], rng, depth=4, amount=0.12)]
        d.polygon(sea, fill=SEA)
        d.line(sea + sea[:1], fill=INK, width=w(3), joint='curve')
        blocked_draw.polygon(sea, fill=255)
    if spec.get('river'):
        river = [p(x, y) for x, y in roughen(spec['river'], rng, depth=3, amount=0.15, closed=False)]
        d.line(river, fill=RIVER, width=w(34), joint='curve')
        blocked_draw.line(river, fill=255, width=w(60), joint='curve')

    walls = [p(x, y) for x, y in spec['walls']]
    inside = Image.new('L', (W, H), 0)
    ImageDraw.Draw(inside).polygon(walls, fill=255)
    if spec.get('rocks'):  # dentro de la muralla no hay peñas
        canvas.image.paste(PAPER, None, inside)

    # Calles: de la plaza a cada puerta y a cada `ends`, y callejones que salen de ellas.
    plaza = p(*spec['plaza'])
    streets = [[plaza, p(*end)] for end in (*spec['gates'], *spec.get('ends', ()))]
    for _ in range(spec.get('lanes', 10)):
        a = rng.choice(streets)
        t = rng.uniform(0.25, 0.8)
        sx, sy = a[0][0] + (a[1][0] - a[0][0]) * t, a[0][1] + (a[1][1] - a[0][1]) * t
        ang = math.atan2(a[1][1] - a[0][1], a[1][0] - a[0][0]) + rng.choice((1, -1)) * rng.uniform(1.2, 1.9)
        length = rng.uniform(0.08, 0.2) * W
        streets.append([(sx, sy), (sx + math.cos(ang) * length, sy + math.sin(ang) * length)])
    paving = Image.new('L', (W, H), 0)  # las calles, solo dentro de la muralla
    for street in streets:
        ImageDraw.Draw(paving).line(street, fill=255, width=w(18))
        blocked_draw.line(street, fill=255, width=w(30))
    canvas.image.paste(PAPER_DARK, None, ImageChops.multiply(paving, inside))  # sobre el río, un puente
    pr = s(46)
    d.ellipse([plaza[0] - pr, plaza[1] - pr, plaza[0] + pr, plaza[1] + pr], fill=PAPER_DARK, outline=INK_SOFT,
              width=w(2))
    blocked_draw.ellipse([plaza[0] - pr * 1.2, plaza[1] - pr * 1.2, plaza[0] + pr * 1.2, plaza[1] + pr * 1.2],
                         fill=255)
    d.ellipse([plaza[0] - pr * 0.2, plaza[1] - pr * 0.2, plaza[0] + pr * 0.2, plaza[1] + pr * 0.2], fill=SEA,
              outline=INK)

    # Los edificios que son lugares del juego, en su zona (la que se guarda en la base de datos).
    for child, style in spec['buildings'].items():
        zx, zy, zw, zh = C.ZONES[child]
        box = [zx * W + s(8), zy * H + s(8), (zx + zw) * W - s(8), (zy + zh) * H - s(8)]
        blocked_draw.rectangle([box[0] - s(14), box[1] - s(14), box[2] + s(14), box[3] + s(14)], fill=255)
        _building(canvas, box, style, rng)

    # Casas: rectángulos dentro de la muralla, sin pisar calles, agua ni edificios.
    free = ImageChops.subtract(inside, blocked)
    free_draw = ImageDraw.Draw(free)
    for _ in range(spec.get('houses', 260) * 3):
        hw, hh = s(rng.uniform(20, 42)), s(rng.uniform(16, 34))
        x, y = rng.uniform(0, W - hw), rng.uniform(0, H - hh)
        corners = [(x, y), (x + hw, y), (x, y + hh), (x + hw, y + hh), (x + hw / 2, y + hh / 2)]
        if all(free.getpixel((int(cx), int(cy))) == 255 for cx, cy in corners):
            d.rectangle([x, y, x + hw, y + hh], fill=ROOF, outline=INK, width=w(1.6))
            free_draw.rectangle([x - s(5), y - s(5), x + hw + s(5), y + hh + s(5)], fill=0)

    # Muralla con torres y puertas.
    d.line(walls + walls[:1], fill=INK, width=w(10), joint='curve')
    for x, y in walls:
        r = s(14)
        d.ellipse([x - r, y - r, x + r, y + r], fill=MOUNTAIN, outline=INK, width=w(3))
    for gx, gy in spec['gates']:
        x, y = p(gx, gy)
        r = s(20)
        d.rectangle([x - r, y - r, x + r, y + r], fill=PAPER_DARK, outline=INK, width=w(4))

    # Campo alrededor: árboles fuera de la muralla, sin pisar el agua.
    outside = ImageChops.invert(ImageChops.lighter(inside, blocked))
    for _ in range(160):
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        if outside.getpixel((int(x), int(y))) == 255:
            tree(d, x, y, s(rng.uniform(8, 13)), w(1.5))
    frame(canvas)
    return canvas.finish()


# --- Plano de un edificio por dentro --------------------------------------------------------------

def floor_plan(slug: str, size=None) -> bytes:
    """Plano de un edificio (`C.PLANS[slug]`): cada estancia que es un lugar del juego es una sala
    con muros gruesos, con puertas entre las que tienen camino y algún detalle según su papel."""
    spec = C.PLANS[slug]
    canvas = Canvas(PENINSULA, size, background=PAPER_DARK, zoom=1.0)
    d, W, H, s, w = canvas.draw, canvas.W, canvas.H, canvas.s, canvas.w
    wall = w(14)
    boxes = {}
    for child in spec['rooms']:
        zx, zy, zw, zh = C.ZONES[child]
        boxes[child] = [zx * W, zy * H, (zx + zw) * W, (zy + zh) * H]
    rng = random.Random(stable_seed('plan', slug))
    for _ in range(900):  # empedrado de fuera
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        d.ellipse([x - s(6), y - s(4), x + s(6), y + s(4)], outline=INK_SOFT, width=1)
    for box in boxes.values():
        d.rectangle(box, fill=PAPER, outline=INK, width=wall)
        for gx in range(int(box[0]) + wall * 3, int(box[2]) - wall, wall * 4):  # losas
            d.line([gx, box[1] + wall, gx, box[3] - wall], fill=PAPER_DARK, width=1)
    door = s(40)
    for a, b in spec['doors']:
        (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = boxes[a], boxes[b]
        if abs(ax1 - bx0) < wall * 2 or abs(bx1 - ax0) < wall * 2:  # comparten una pared vertical
            x = ax1 if abs(ax1 - bx0) < wall * 2 else ax0
            y = (max(ay0, by0) + min(ay1, by1)) / 2
            d.rectangle([x - wall, y - door, x + wall, y + door], fill=PAPER)
        else:  # comparten una pared horizontal: la puerta, en el centro de una sala si cae en la pared
            y = ay1 if abs(ay1 - by0) < wall * 2 else ay0
            low, high = max(ax0, bx0) + door, min(ax1, bx1) - door
            centers = [c for c in ((ax0 + ax1) / 2, (bx0 + bx1) / 2) if low <= c <= high]
            x = centers[-1] if centers else (low + high) / 2
            d.rectangle([x - door, y - wall, x + door, y + wall], fill=PAPER)
    x0, y0, x1, y1 = boxes[spec['entrance']]  # la puerta de fuera, abajo
    d.rectangle([(x0 + x1) / 2 - door * 1.4, y1 - wall, (x0 + x1) / 2 + door * 1.4, y1 + wall], fill=GOLD)

    for child, detail in spec['rooms'].items():
        x0, y0, x1, y1 = boxes[child]
        bw, bh = x1 - x0, y1 - y0
        if detail == 'columns':
            for fx in (0.25, 0.75):
                for fy in (0.35, 0.6, 0.85):
                    cx, cy, r = x0 + bw * fx, y0 + bh * fy, s(16)
                    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=MOUNTAIN, outline=INK, width=w(3))
            cx, cy = (x0 + x1) / 2, y0 + bh * 0.2  # el trono, con su alfombra hasta la puerta
            d.rectangle([cx - s(40), cy + s(30), cx + s(40), y1], fill=ROOF)
            d.rectangle([cx - s(34), cy - s(26), cx + s(34), cy + s(30)], fill=GOLD, outline=INK, width=w(4))
        elif detail == 'cells':
            bar_y = y0 + bh * 0.55
            for i in range(1, 4):
                x = x0 + bw * i / 4
                d.line([x, y0 + wall, x, bar_y], fill=INK, width=w(6))
            for j in range(24):
                bx = x0 + wall + (bw - 2 * wall) * (j + 0.5) / 24
                d.line([bx, bar_y - s(6), bx, bar_y + s(6)], fill=INK, width=w(3))
            d.line([x0 + wall, bar_y, x1 - wall, bar_y], fill=INK, width=w(3))
        elif detail == 'yard':
            for i in range(4):
                cx, cy, r = x0 + bw * (0.55 + i * 0.12), y0 + bh * 0.3, s(20)
                d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=PAPER_DARK, outline=INK_SOFT, width=w(4))
                d.ellipse([cx - r / 3, cy - r / 3, cx + r / 3, cy + r / 3], fill=BORDER)  # dianas
            d.rectangle([x0 + bw * 0.1, y0 + bh * 0.55, x0 + bw * 0.4, y0 + bh * 0.8], outline=INK_SOFT,
                        width=w(4))  # el corral de prácticas
    frame(canvas)
    return canvas.finish()


# --- Ilustraciones -------------------------------------------------------------------------------

THEMES = {
    # cielo arriba, cielo abajo, tierra lejana, tierra cercana
    'town': ((120, 150, 190), (236, 200, 150), (120, 130, 140), (90, 100, 80)),
    'bridge': ((140, 170, 200), (240, 214, 170), (130, 150, 120), (96, 120, 80)),
    'port': ((110, 150, 190), (240, 210, 170), (70, 110, 140), (60, 90, 120)),
    'mountain': ((90, 120, 170), (210, 214, 225), (120, 130, 150), (80, 90, 100)),
    'forest': ((70, 100, 90), (180, 196, 160), (50, 80, 60), (30, 50, 36)),
    'ruins': ((80, 90, 120), (200, 170, 150), (60, 80, 70), (40, 56, 46)),
    'cliffs': ((100, 140, 180), (226, 214, 196), (90, 110, 130), (110, 100, 90)),
    'fields': ((130, 170, 210), (250, 226, 170), (170, 160, 90), (130, 130, 60)),
}
INTERIORS = {
    # pared, suelo, luz
    'tavern': ((96, 62, 40), (70, 46, 30), (255, 170, 80)),
    'hall': ((120, 116, 110), (90, 84, 78), (255, 220, 160)),
    'cellar': ((54, 56, 64), (36, 38, 44), (200, 150, 90)),
}


def _ridge(rng: random.Random, W: int, base: float, rough: float, steps: int = 7):
    """Línea de cerros (en píxeles) alrededor de la altura `base`."""
    points = [(0.0, base), (1.0, base)]
    for _ in range(steps):
        nxt = []
        for (x1, y1), (x2, y2) in pairwise(points):
            nxt += [(x1, y1), ((x1 + x2) / 2, (y1 + y2) / 2 + (rng.random() - 0.5) * rough * (x2 - x1))]
        nxt.append(points[-1])
        points = nxt
    return [(x * W, y) for x, y in points]


def _shade(color, amount: int):
    return tuple(max(0, c - amount) for c in color)


def illustration(key: str, size=None) -> bytes:
    """Una ilustración sencilla para un lugar: paisaje (`THEMES`) o interior (`INTERIORS`)."""
    canvas = Canvas(PENINSULA, size or ILLUSTRATION_SIZE, background=PAPER, zoom=1.0)
    rng = random.Random(stable_seed('illustration', key))
    if key in INTERIORS:
        _interior(canvas, key)
    else:
        _landscape(canvas, key, rng)
    return canvas.finish(grain=0.2)


def _landscape(canvas: Canvas, key: str, rng: random.Random):
    d, W, H, s, w = canvas.draw, canvas.W, canvas.H, canvas.s, canvas.w
    top, bottom, far, near = THEMES[key]
    for y in range(H):  # cielo en degradado
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bottom, strict=True)))
    sun_x, sun_y, r = W * rng.uniform(0.6, 0.85), H * 0.28, s(70)
    glow = Image.new('L', (W, H), 0)
    ImageDraw.Draw(glow).ellipse([sun_x - r * 2.5, sun_y - r * 2.5, sun_x + r * 2.5, sun_y + r * 2.5], fill=110)
    canvas.image.paste((255, 240, 200), (0, 0), glow.filter(ImageFilter.GaussianBlur(s(60))))
    d.ellipse([sun_x - r, sun_y - r, sun_x + r, sun_y + r], fill=(255, 244, 214))

    if key in ('town', 'ruins'):  # cordillera al fondo
        peaks = _ridge(rng, W, H * 0.5, H * 0.9, steps=5)
        d.polygon([*peaks, (W, H), (0, H)], fill=tuple((c + f) // 2 for c, f in zip(far, bottom, strict=True)))
    if key == 'mountain':  # picos nevados, de los lejanos a los cercanos
        for row, color in ((0, tuple((c + f) // 2 for c, f in zip(far, bottom, strict=True))), (1, far)):
            for _ in range(5 + row):
                px, half = rng.uniform(-0.05, 1.05) * W, s(rng.uniform(220, 380))
                peak, foot = H * rng.uniform(0.12, 0.3) + row * H * 0.12, H * 0.8
                d.polygon([(px - half, foot), (px, peak), (px + half, foot)], fill=color)
                cap = (foot - peak) * 0.22
                d.polygon([(px - half * cap / (foot - peak), peak + cap), (px, peak),
                           (px + half * cap / (foot - peak), peak + cap)], fill=SNOW)
    hills = _ridge(rng, W, H * 0.62, H * 0.35)
    d.polygon([*hills, (W, H), (0, H)], fill=far)
    if key in ('port', 'cliffs'):  # mar delante
        sea_y = H * 0.66
        d.rectangle([0, sea_y, W, H], fill=(70, 110, 140))
        for _ in range(60):
            x, y = rng.uniform(0, W), rng.uniform(sea_y, H)
            d.line([x, y, x + s(rng.uniform(20, 60)), y], fill=(150, 190, 210), width=w(2))
    if key == 'cliffs':
        d.polygon([(0, H * 0.4), (W * 0.35, H * 0.45), (W * 0.42, H * 0.9), (0, H)], fill=near)
    if key in ('town', 'bridge', 'port'):
        _skyline(canvas, key, rng, near)
    if key in ('forest', 'ruins'):
        if key == 'ruins':  # torre partida
            tx = W * 0.55
            d.polygon([(tx, H), (tx, H * 0.3), (tx + s(60), H * 0.36), (tx + s(90), H * 0.26),
                       (tx + s(150), H * 0.4), (tx + s(150), H)], fill=near)
        for layer, color in ((0.75, far), (0.9, near)):
            for _ in range(28):
                x, th = rng.uniform(0, W), s(rng.uniform(140, 260))
                y = H * layer + rng.uniform(-s(20), s(40))
                d.polygon([(x, y - th), (x - th * 0.28, y), (x + th * 0.28, y)], fill=color)
    if key == 'fields':  # hileras de viñas
        for i in range(9):
            y = H * 0.72 + i * s(30)
            d.line([0, y, W, y - s(30)], fill=near, width=w(8))
    if key not in ('port', 'cliffs'):
        ground = _ridge(rng, W, H * 0.92, H * 0.08)
        d.polygon([*ground, (W, H), (0, H)], fill=near)
    if key == 'mountain':  # el sendero que sube
        d.line([(W * 0.2, H), (W * 0.42, H * 0.86), (W * 0.34, H * 0.76), (W * 0.5, H * 0.66)],
               fill=PAPER_DARK, width=w(14), joint='curve')


def _skyline(canvas: Canvas, key: str, rng: random.Random, color):
    """Tejados y una torre y, según el sitio, un puente o barcos y un faro."""
    d, W, H, s, w = canvas.draw, canvas.W, canvas.H, canvas.s, canvas.w
    base = H * (0.66 if key == 'port' else 0.74)
    x = W * 0.06
    while x < W * 0.94:
        hw, hh = s(rng.uniform(50, 90)), s(rng.uniform(50, 110))
        d.rectangle([x, base - hh, x + hw, base + s(4)], fill=color)
        d.polygon([(x - s(6), base - hh), (x + hw / 2, base - hh - s(40)), (x + hw + s(6), base - hh)], fill=color)
        x += hw + s(rng.uniform(4, 20))
    tx = W * rng.uniform(0.3, 0.5)
    d.rectangle([tx, base - s(260), tx + s(50), base], fill=color)
    d.polygon([(tx - s(10), base - s(260)), (tx + s(25), base - s(330)), (tx + s(60), base - s(260))], fill=color)
    if key == 'bridge':  # el puente viejo, con sus arcos sobre el río
        water = (80, 120, 150)
        d.rectangle([0, H * 0.82, W, H], fill=water)
        d.rectangle([W * 0.05, H * 0.76, W * 0.95, H * 0.81], fill=_shade(color, 10))
        for i in range(5):
            ax = W * (0.07 + i * 0.18)
            d.pieslice([ax, H * 0.79, ax + W * 0.14, H * 0.99], 180, 360, fill=water)
    if key == 'port':  # barcos en el agua y el faro
        for _ in range(4):
            mx = rng.uniform(W * 0.1, W * 0.8)
            d.line([mx, base + s(60), mx, base - s(200)], fill=color, width=w(6))
            d.polygon([(mx - s(70), base + s(50)), (mx + s(70), base + s(50)), (mx + s(50), base + s(90)),
                       (mx - s(50), base + s(90))], fill=color)
        lx = W * 0.88
        d.polygon([(lx - s(24), H * 0.66), (lx - s(14), H * 0.3), (lx + s(14), H * 0.3), (lx + s(24), H * 0.66)],
                  fill=color)
        d.ellipse([lx - s(30), H * 0.26, lx + s(30), H * 0.32], fill=(255, 220, 140))


def _interior(canvas: Canvas, key: str):
    d, W, H, s, w = canvas.draw, canvas.W, canvas.H, canvas.s, canvas.w
    wall, floor, light = INTERIORS[key]
    d.rectangle([0, 0, W, H], fill=wall)
    brick_h, brick_w = w(40), w(120)
    for row in range(0, H, brick_h):  # sillares
        offset = brick_w // 2 if (row // brick_h) % 2 else 0
        for x in range(-offset, W, brick_w):
            d.rectangle([x, row, x + brick_w, row + brick_h], outline=_shade(wall, 18), width=w(2))
    d.rectangle([0, H * 0.72, W, H], fill=floor)
    for i in range(3):  # arcos
        ax = W * (0.12 + i * 0.3)
        d.rectangle([ax, H * 0.3, ax + W * 0.16, H * 0.72], fill=_shade(wall, 30))
        d.pieslice([ax, H * 0.2, ax + W * 0.16, H * 0.4], 180, 360, fill=_shade(wall, 30))
    fx, fy = W * (0.78 if key == 'cellar' else 0.5), H * 0.62
    glow = Image.new('L', (W, H), 0)
    ImageDraw.Draw(glow).ellipse([fx - s(420), fy - s(320), fx + s(420), fy + s(320)], fill=150)
    canvas.image.paste(light, (0, 0), glow.filter(ImageFilter.GaussianBlur(s(110))))
    wood = (50, 32, 20)
    if key == 'tavern':  # chimenea, mesas y jarras
        d.rectangle([fx - s(120), fy - s(150), fx + s(120), fy + s(70)], fill=(60, 40, 30))
        d.polygon([(fx - s(60), fy + s(60)), (fx, fy - s(70)), (fx + s(60), fy + s(60))], fill=(255, 150, 60))
        for tx in (W * 0.18, W * 0.8):
            d.rectangle([tx - s(120), H * 0.78, tx + s(120), H * 0.8], fill=wood)
            d.rectangle([tx - s(100), H * 0.8, tx - s(88), H * 0.92], fill=wood)
            d.rectangle([tx + s(88), H * 0.8, tx + s(100), H * 0.92], fill=wood)
            d.rectangle([tx - s(20), H * 0.75, tx, H * 0.78], fill=(200, 170, 120))
    elif key == 'hall':  # alfombra, estandartes y trono
        d.polygon([(W * 0.42, H), (W * 0.58, H), (W * 0.53, H * 0.72), (W * 0.47, H * 0.72)], fill=(140, 40, 40))
        for bx in (W * 0.27, W * 0.73):
            d.rectangle([bx - s(30), H * 0.1, bx + s(30), H * 0.4], fill=(120, 30, 34))
            d.ellipse([bx - s(12), H * 0.2, bx + s(12), H * 0.2 + s(24)], fill=GOLD)
        d.rectangle([W * 0.47, H * 0.52, W * 0.53, H * 0.72], fill=GOLD)
    else:  # barrotes y antorcha
        for i in range(12):
            bx = W * 0.08 + i * s(36)
            d.line([bx, H * 0.3, bx, H * 0.72], fill=(20, 20, 24), width=w(8))
        d.line([fx, fy - s(40), fx, fy + s(40)], fill=wood, width=w(10))
        d.ellipse([fx - s(18), fy - s(80), fx + s(18), fy - s(30)], fill=(255, 180, 80))


# --- Qué se dibuja ---------------------------------------------------------------------------------

def draw_map(key: str, size=None) -> bytes:
    """El mapa `C.MAPS[key]`: la península, un reino, una ciudad o un plano."""
    kind, target = C.MAPS[key][1]
    if kind == 'region':
        return region_map(kingdom_view(target) if target else PENINSULA, target, size)
    if kind == 'town':
        return town_map(target, size)
    return floor_plan(target, size)
