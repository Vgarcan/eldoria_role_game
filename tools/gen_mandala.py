"""Genera los anillos del mandala rúnico de la pantalla de carga de la entrada (main/gate.html).

Uso (desde la raíz del proyecto):
    python tools/gen_mandala.py                    # escribe static/imgs/gate/ring-*.svg
    python tools/gen_mandala.py otra/carpeta

Tres anillos en archivos aparte para que el CSS gire cada uno por su lado (css/pages/gate.css).
Las runas son el futhark antiguo dibujado con trazos rectos: no dependen de que el móvil tenga una
fuente con runas. El brillo de neón es un filtro quieto dentro del SVG; el movimiento va en CSS.
Es determinista: volver a ejecutarlo produce los mismos archivos.
"""
import math
import sys
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else 'static/imgs/gate')
OUT.mkdir(parents=True, exist_ok=True)

# Futhark antiguo, trazos rectos en una caja de 8 x 14.
RUNES = [
    'M2 0V14M2 5L7 1M2 9L7 5',            # fehu
    'M1 14V0L7 4V14',                      # uruz
    'M2 0V14M2 4L6 7L2 10',                # thurisaz
    'M2 0V14M2 0L7 4M2 4L7 8',             # ansuz
    'M2 14V0L6 3.5L2 7L7 14',              # raido
    'M6 3L2 7L6 11',                       # kaunan
    'M1 1L7 13M7 1L1 13',                  # gebo
    'M2 14V0L6 3.5L2 7',                   # wunjo
    'M1 0V14M7 0V14M1 5L7 9',              # hagalaz
    'M4 0V14M1 5L7 9',                     # naudiz
    'M4 0V14',                             # isaz
    'M3.5 1L0.5 4.5L3.5 8M4.5 6L7.5 9.5L4.5 13',  # jera
    'M4 0V14M4 0L7 3M4 14L1 11',           # eihwaz
    'M2 0V14M2 0L6 3L7.5 1M2 14L6 11L7.5 13',  # perth
    'M4 0V14M4 6L0.5 2M4 6L7.5 2',         # algiz
    'M6 0.5L2 5L6 9L2 13.5',               # sowilo
    'M4 0V14M4 0L0.5 4M4 0L7.5 4',         # tiwaz
    'M2 0V14L6 10.5L2 7L6 3.5L2 0',        # berkanan
    'M1 14V0L4 4L7 0V14',                  # ehwaz
    'M1 14V0L7 6M7 14V0L1 6',              # mannaz
    'M2 14V0L7 4',                         # laguz
    'M4 1L7.5 7L4 13L0.5 7Z',              # ingwaz
    'M0.5 0V14M7.5 0V14M0.5 0L7.5 14M7.5 0L0.5 14',  # dagaz
    'M4 0L7.5 4L1 14M4 0L0.5 4L7 14',      # othala
]
C = 200
CYAN, BLUE, VIOLET, PALE = '#6ff6ff', '#3f8cff', '#a070ff', '#d6fbff'

GLOW = ('<filter id="g" x="-8%" y="-8%" width="116%" height="116%" color-interpolation-filters="sRGB">'
        '<feGaussianBlur in="SourceGraphic" stdDeviation="3.2" result="w"/>'
        '<feGaussianBlur in="SourceGraphic" stdDeviation="1.1" result="n"/>'
        '<feMerge><feMergeNode in="w"/><feMergeNode in="n"/><feMergeNode in="SourceGraphic"/></feMerge></filter>')


def svg(body, defs=''):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400" width="400" height="400">'
            f'<defs>{GLOW}{defs}</defs><g filter="url(#g)" fill="none" stroke-linecap="round" '
            f'stroke-linejoin="round">{body}</g></svg>\n')


def f(x):
    return f'{x:.2f}'.rstrip('0').rstrip('.')


def runes(indices, radius, scale, color, width):
    out = [f'<g stroke="{color}" stroke-width="{f(width / scale)}">']
    step = 360 / len(indices)
    for n, i in enumerate(indices):
        x, y = C - 4 * scale, C - radius - 7 * scale
        out.append(f'<path d="{RUNES[i]}" transform="rotate({f(n * step)} {C} {C}) translate({f(x)} {f(y)}) '
                   f'scale({f(scale)})"/>')
    out.append('</g>')
    return ''.join(out)


def point(r, deg):
    a = math.radians(deg - 90)
    return C + r * math.cos(a), C + r * math.sin(a)


def polygon(r, degs):
    return 'M' + 'L'.join(f'{f(x)} {f(y)}' for x, y in (point(r, d) for d in degs)) + 'Z'


def dots(r, count, offset, size, color):
    return ''.join(f'<circle cx="{f(x)}" cy="{f(y)}" r="{size}" fill="{color}" stroke="none"/>'
                   for x, y in (point(r, offset + k * 360 / count) for k in range(count)))


def ticks(r1, r2, count, offset, color, width):
    d = ''.join(f'M{f(point(r1, offset + k * 360 / count)[0])} {f(point(r1, offset + k * 360 / count)[1])}'
                f'L{f(point(r2, offset + k * 360 / count)[0])} {f(point(r2, offset + k * 360 / count)[1])}'
                for k in range(count))
    return f'<path d="{d}" stroke="{color}" stroke-width="{width}"/>'


outer = svg(
    f'<circle cx="{C}" cy="{C}" r="186" stroke="{BLUE}" stroke-width="1.4"/>'
    f'<circle cx="{C}" cy="{C}" r="181" stroke="{BLUE}" stroke-width="0.6" opacity="0.7"/>'
    f'<circle cx="{C}" cy="{C}" r="158" stroke="{CYAN}" stroke-width="1.6"/>'
    + runes(range(24), 170, 1.12, PALE, 1.5)
    + dots(170, 24, 7.5, 1.5, CYAN)
)

middle = svg(
    f'<circle cx="{C}" cy="{C}" r="148" stroke="{VIOLET}" stroke-width="1.6" stroke-dasharray="2 7"/>'
    + ticks(140, 148, 36, 0, VIOLET, 1)
    + f'<path d="{polygon(140, [0, 120, 240])}{polygon(140, [60, 180, 300])}" stroke="{CYAN}" stroke-width="1.5"/>'
    + f'<circle cx="{C}" cy="{C}" r="70" stroke="{BLUE}" stroke-width="1.3"/>'
    + dots(140, 6, 0, 3.2, PALE) + dots(140, 6, 60, 2.2, VIOLET)
)

inner = svg(
    f'<circle cx="{C}" cy="{C}" r="62" stroke="{VIOLET}" stroke-width="1.4"/>'
    + runes([14, 16, 15, 21, 23, 22, 3, 5], 50, 0.78, PALE, 1.3)
    + f'<circle cx="{C}" cy="{C}" r="38" stroke="{CYAN}" stroke-width="1"/>'
    + f'<path d="{polygon(34, [0, 90, 180, 270])}{polygon(34, [45, 135, 225, 315])}" '
    f'stroke="{BLUE}" stroke-width="1.1"/>'
)

for name, content in (('ring-outer', outer), ('ring-middle', middle), ('ring-inner', inner)):
    (OUT / f'{name}.svg').write_text(content, encoding='utf-8')
    print(name, len(content.encode()), 'bytes')
