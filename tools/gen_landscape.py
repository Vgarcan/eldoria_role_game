"""Genera el paisaje nocturno vectorial de la interfaz (montañas, castillo, niebla y pinos).

Uso (desde la raíz del proyecto):
    python tools/gen_landscape.py static/imgs/ui/landscape.svg            # con cielo, estrellas y luna (cabecera)
    python tools/gen_landscape.py static/imgs/ui/landscape-land.svg land  # solo terreno, fondo transparente

Es determinista (semilla fija): volver a ejecutarlo produce el mismo archivo.
"""
import random
import sys

rnd = random.Random(7)
W, H = 1600, 400

def pine(x, base, h, w):
    # pino de tres pisos
    tiers = []
    for i, (top, half) in enumerate(((0.0, 0.42), (0.28, 0.36), (0.52, 0.30))):
        ty = base - h + top * h
        by = base - h + (top + 0.5) * h if i < 2 else base - h * 0.08
        tiers.append(f'M{x:.0f} {ty:.0f}L{x - w * half * 2:.0f} {by:.0f}L{x + w * half * 2:.0f} {by:.0f}Z')
    trunk = f'M{x - w*0.08:.0f} {base - h*0.1:.0f}h{w*0.16:.0f}v{h*0.1:.0f}h{-w*0.16:.0f}Z'
    return ''.join(tiers) + trunk

def forest(y0, y1, count, hmin, hmax, wfac):
    d = []
    for _ in range(count):
        x = rnd.uniform(-20, W + 20)
        h = rnd.uniform(hmin, hmax)
        base = rnd.uniform(y0, y1)
        d.append((base, pine(x, base, h, h * wfac)))
    d.sort()
    return ''.join(p for _, p in d)

def ridge(points):
    return 'M' + ' L'.join(f'{x:.0f} {y:.0f}' for x, y in points) + f' L{W} {H} L0 {H}Z'

far = [(0, 250), (90, 205), (170, 228), (260, 150), (330, 185), (420, 120), (500, 175), (560, 160), (650, 215),
       (760, 170), (850, 110), (930, 160), (1010, 140), (1100, 195), (1200, 135), (1290, 175), (1380, 120),
       (1470, 180), (1540, 160), (1600, 200)]
mid = [(0, 300), (120, 255), (230, 285), (330, 230), (440, 275), (560, 245), (690, 290), (800, 250), (920, 280),
       (1040, 238), (1160, 282), (1280, 250), (1400, 286), (1500, 258), (1600, 280)]

def snow(points):
    out = []
    for i in range(1, len(points) - 1):
        (x0, y0), (x, y), (x1, y1) = points[i - 1], points[i], points[i + 1]
        if y < y0 and y < y1 and y < 175:
            out.append(f'M{x - (x - x0) * 0.28:.0f} {y + (y0 - y) * 0.28:.0f} L{x:.0f} {y:.0f} L{x + (x1 - x) * 0.28:.0f} {y + (y1 - y) * 0.28:.0f} L{x + 4:.0f} {y + 18:.0f} L{x - 6:.0f} {y + 12:.0f}Z')
    return ''.join(out)

stars = []
for i in range(80):
    x, y = rnd.uniform(0, W), rnd.uniform(0, 230) ** 1.0
    r = rnd.choice([0.6, 0.8, 0.9, 1.1, 1.3, 1.7])
    cls = f' class="tw tw{i % 4}"' if r > 1.0 else ''
    stars.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}"{cls}/>')

castle = ('M300 150v-22h6v-8h4v8h6v22h6v-34h-4l8-14 8 14h-4v34h8v-16h5v-6h3v6h5v16h4v-26h-3l7-12 7 12h-3v26z')

LAND_ONLY = len(sys.argv) > 2 and sys.argv[2] == 'land'
SKY = '' if LAND_ONLY else f'''  <rect width="{W}" height="{H}" fill="url(#ls-sky)"/>
  <g fill="#fdf3d6">{''.join(stars)}</g>
  <circle cx="1235" cy="78" r="95" fill="url(#ls-moon-glow)"/>
  <circle cx="1235" cy="78" r="24" fill="#f8ecca"/>
  <circle cx="1243" cy="72" r="20" fill="#f1dfb0" opacity=".55"/>
'''
svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMax slice">
  <style>
    .tw{{animation:tw 4s ease-in-out infinite}} .tw1{{animation-delay:-1s}} .tw2{{animation-delay:-2.2s;animation-duration:5.5s}} .tw3{{animation-delay:-3.1s;animation-duration:3.2s}}
    @keyframes tw{{0%,100%{{opacity:1}}50%{{opacity:.25}}}}
    .mist{{animation:drift 38s ease-in-out infinite alternate}} .mist2{{animation-duration:52s;animation-direction:alternate-reverse}}
    @keyframes drift{{from{{transform:translateX(-60px)}}to{{transform:translateX(60px)}}}}
    .lights rect{{animation:flick 3s steps(2) infinite}} .lights rect:nth-child(2){{animation-delay:-1.3s}}
    @keyframes flick{{0%,100%{{opacity:1}}50%{{opacity:.55}}}}
    @media (prefers-reduced-motion: reduce){{*{{animation:none!important}}}}
  </style>
  <defs>
    <linearGradient id="ls-sky" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#060f1c"/><stop offset=".45" stop-color="#0f2740"/>
      <stop offset=".78" stop-color="#26496a"/><stop offset="1" stop-color="#3f6584"/>
    </linearGradient>
    <radialGradient id="ls-moon-glow"><stop offset="0" stop-color="#f6e7bf" stop-opacity=".55"/><stop offset="1" stop-color="#f6e7bf" stop-opacity="0"/></radialGradient>
    <linearGradient id="ls-far" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a5874"/><stop offset="1" stop-color="#22394f"/></linearGradient>
    <linearGradient id="ls-mid" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1d3750"/><stop offset="1" stop-color="#11243a"/></linearGradient>
    <filter id="ls-blur" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="14"/></filter>
  </defs>
{SKY}  <path d="{ridge(far)}" fill="url(#ls-far)"/>
  <path d="{snow(far)}" fill="#c9d6e0" opacity=".55"/>
  <g transform="translate(88 -26)">
    <path d="M286 152 L300 140 L366 138 L380 152Z" fill="#2c4761"/>
    <path d="{castle}" fill="#1a2f45"/>
    <g class="lights" fill="#f3c26b"><rect x="315" y="128" width="2" height="3"/><rect x="333" y="122" width="2" height="3"/><rect x="357" y="134" width="2" height="3"/></g>
  </g>
  <g class="mist" filter="url(#ls-blur)" fill="#9fb8cc" opacity=".22">
    <ellipse cx="380" cy="240" rx="360" ry="26"/><ellipse cx="1180" cy="230" rx="420" ry="24"/>
  </g>
  <path d="{ridge(mid)}" fill="url(#ls-mid)"/>
  <path d="{forest(300, 345, 70, 60, 105, 0.42)}" fill="#0e2134"/>
  <g class="mist mist2" filter="url(#ls-blur)" fill="#b7c9d6" opacity=".16">
    <ellipse cx="800" cy="335" rx="700" ry="22"/>
  </g>
  <path d="{forest(360, 405, 52, 80, 145, 0.4)}" fill="#07121f"/>
</svg>
'''
open(sys.argv[1], 'w', encoding='utf8').write(svg)
print(len(svg), 'bytes')
