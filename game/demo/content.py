"""Los datos de la demo: el mundo, los objetos, las tiendas, los escenarios, las cuentas y las partidas.

Solo datos: los crea `manage.py seed_demo` (game/management/commands/seed_demo.py) y los dibuja
`maps.py`. Para cambiar la demo, se cambia aquí y se vuelve a ejecutar el comando.

Convenciones (docs/demo.md):
- Todas las claves empiezan por `demo_`: así el comando encuentra lo suyo y `--remove` lo borra sin
  tocar nada más.
- Los títulos de las imágenes y los nombres de los escenarios llevan «(demo)» o «Demo ·», para que
  en el taller se vea qué es de la demo. Las descripciones no: las lee el narrador.
- Los valores (precios, minutos, existencias) son de DEMOSTRACIÓN, no del autor.
- No hay historia ni NPC con nombre: eso lo pone el autor (AGENTS.md, regla 8).

Coordenadas:
- Del mapa de la península: x e y de 0 a 1 sobre todo el mapa. El norte de la península sigue por
  arriba (y < 0): es tierra firme.
- De un plano (ciudad o castillo): fracciones de ese plano, igual que las zonas que se guardan.
"""
from __future__ import annotations

SEED = 1713  # misma semilla, mismos mapas y mismos héroes
PREFIX = 'demo_'
EMAIL_DOMAIN = 'eldoria.example.com'

# --- Geometría de la península -------------------------------------------------------------------

# La costa, en el sentido de las agujas del reloj. Los puntos de arriba (y < 0) cierran la tierra
# firme del norte, fuera del mapa de la península pero dentro del mapa del Reino del Norte.
COAST = [
    (0.02, -1.0), (0.98, -1.0), (0.97, -0.5), (0.96, -0.2), (0.955, -0.08), (0.95, 0.02), (0.90, 0.12),
    (0.87, 0.22), (0.85, 0.31), (0.86, 0.39), (0.82, 0.43), (0.83, 0.47), (0.87, 0.51), (0.84, 0.59),
    (0.79, 0.65), (0.73, 0.72), (0.70, 0.80), (0.66, 0.89), (0.59, 0.95), (0.50, 0.98), (0.40, 0.95),
    (0.34, 0.88), (0.30, 0.78), (0.25, 0.70), (0.19, 0.63), (0.15, 0.54), (0.17, 0.44), (0.13, 0.36),
    (0.10, 0.25), (0.07, 0.14), (0.05, 0.04), (0.045, -0.08), (0.04, -0.2), (0.03, -0.5),
]

# Fronteras entre reinos. Cada tramo empieza y acaba donde otro: los reinos se forman con ellos
# (maps.kingdom_shapes), así que el color de cada reino y la línea de la frontera coinciden.
BORDER_LINES = {
    'nl': [(-0.1, 0.33), (0.15, 0.32), (0.32, 0.30), (0.50, 0.33)],   # norte | oeste
    'nr': [(0.50, 0.33), (0.66, 0.30), (0.82, 0.32), (1.1, 0.33)],    # norte | este
    'we': [(0.50, 0.33), (0.47, 0.42), (0.52, 0.52), (0.49, 0.60), (0.51, 0.67)],  # oeste | este
    'sl': [(-0.1, 0.66), (0.28, 0.68), (0.51, 0.67)],                  # oeste | sur
    'sr': [(0.51, 0.67), (0.72, 0.65), (1.1, 0.67)],                   # este | sur
}

# Ríos, de la montaña al mar.
RIVERS = [
    [(0.56, 0.10), (0.54, 0.24), (0.50, 0.36), (0.46, 0.50), (0.47, 0.62), (0.50, 0.74), (0.53, 0.84),
     (0.55, 0.97)],
    [(0.30, 0.36), (0.26, 0.45), (0.22, 0.55), (0.17, 0.60)],
    [(0.70, 0.30), (0.74, 0.38), (0.80, 0.41), (0.835, 0.43)],
]

# Montañas: (x, y, tamaño).
MOUNTAINS = [
    (0.20, 0.06, 1.0), (0.25, 0.12, 1.2), (0.29, 0.05, 1.1), (0.31, 0.16, 0.9), (0.40, 0.03, 1.3),
    (0.43, 0.09, 1.0), (0.53, 0.04, 1.2), (0.57, 0.15, 0.9), (0.67, 0.04, 1.1), (0.70, 0.13, 1.2),
    (0.75, 0.06, 1.0), (0.80, 0.15, 0.9), (0.16, 0.20, 0.9), (0.22, 0.24, 0.8), (0.72, 0.22, 0.8),
    (0.62, 0.20, 0.7), (0.35, -0.04, 1.2), (0.48, -0.05, 1.1), (0.60, -0.03, 1.3), (0.80, 0.62, 0.7),
    (0.82, 0.56, 0.6),
]

# Bosques: (x, y, radio, árboles).
FORESTS = [
    (0.31, 0.48, 0.07, 80), (0.40, 0.58, 0.03, 16), (0.24, 0.38, 0.04, 26), (0.66, 0.40, 0.04, 26),
    (0.62, 0.55, 0.035, 18), (0.36, 0.76, 0.03, 14), (0.66, 0.75, 0.03, 12),
]

# Reinos: dónde se marca cada uno en el mapa de la península (su zona) y qué parte de la
# península enseña su propio mapa: (x, y, lado), cuadrada en unidades, así que sale de 1600 x 1000.
KINGDOM_ZONES = {
    'norte': (0.10, 0.02, 0.78, 0.30),
    'oeste': (0.15, 0.33, 0.35, 0.34),
    'este': (0.50, 0.33, 0.36, 0.34),
    'sur': (0.28, 0.67, 0.44, 0.30),
}
KINGDOM_VIEWS = {
    'norte': (0.26, -0.09, 0.46),
    'oeste': (0.16, 0.31, 0.40),
    'este': (0.55, 0.32, 0.40),
    'sur': (0.30, 0.63, 0.40),
}

# Lugares que se ven en los mapas de la península y de los reinos: dónde y con qué símbolo.
MARKERS = {
    'demo_roca_alta': ((0.48, 0.16), 'city'),
    'demo_paso_montana': ((0.36, 0.10), 'wild'),
    'demo_minas': ((0.62, 0.09), 'wild'),
    'demo_bosque_hondo': ((0.33, 0.47), 'wild'),
    'demo_campamento': ((0.40, 0.56), 'village'),
    'demo_puerto_salobre': ((0.79, 0.45), 'city'),
    'demo_acantilados': ((0.76, 0.60), 'wild'),
    'demo_puente_viejo': ((0.50, 0.75), 'city'),
    'demo_aldea_molino': ((0.42, 0.84), 'village'),
    'demo_vinedos': ((0.58, 0.86), 'village'),
}
# Tamaño de la zona de cada símbolo en el mapa de su reino (fracciones de ese mapa).
MARKER_ZONE = {'city': (0.09, 0.12), 'village': (0.07, 0.10), 'wild': (0.08, 0.11)}

# Caminos entre lugares: (desde, hasta, minutos). Los mismos se dibujan en los mapas.
ROUTES = [
    ('demo_roca_alta', 'demo_paso_montana', 90),
    ('demo_roca_alta', 'demo_minas', 120),
    ('demo_roca_alta', 'demo_bosque_hondo', 300),
    ('demo_roca_alta', 'demo_puerto_salobre', 420),
    ('demo_bosque_hondo', 'demo_campamento', 60),
    ('demo_campamento', 'demo_puente_viejo', 360),
    ('demo_puerto_salobre', 'demo_acantilados', 75),
    ('demo_puerto_salobre', 'demo_puente_viejo', 400),
    ('demo_puente_viejo', 'demo_aldea_molino', 50),
    ('demo_puente_viejo', 'demo_vinedos', 40),
]
ROADS = [(a, b) for a, b, _minutes in ROUTES]

# Puertas entre estancias del castillo: también son caminos (en el plano, huecos en el muro).
DOORS = [
    ('demo_patio_armas', 'demo_sala_trono', 1),
    ('demo_patio_armas', 'demo_mazmorra', 2),
]

# --- Planos -------------------------------------------------------------------------------------

# Zonas de los edificios y estancias en el plano del lugar de fuera: (x, y, ancho, alto).
ZONES = {
    # Roca Alta
    'demo_castillo_roca_alta': (0.40, 0.16, 0.22, 0.24),
    'demo_taberna_yunque': (0.22, 0.50, 0.12, 0.14),
    'demo_forja': (0.62, 0.56, 0.12, 0.14),
    # Castillo de Roca Alta (su plano)
    'demo_patio_armas': (0.08, 0.48, 0.52, 0.42),
    'demo_sala_trono': (0.30, 0.08, 0.40, 0.40),
    'demo_mazmorra': (0.60, 0.48, 0.32, 0.42),
    # Puerto Salobre
    'demo_muelles': (0.56, 0.30, 0.13, 0.30),
    'demo_taberna_ancla': (0.36, 0.50, 0.12, 0.14),
    'demo_faro': (0.66, 0.04, 0.08, 0.13),
    # Puente Viejo
    'demo_posada_puente': (0.22, 0.30, 0.12, 0.14),
    'demo_mercado': (0.68, 0.56, 0.14, 0.14),
    'demo_templo': (0.52, 0.16, 0.12, 0.16),
}

# Planos de ciudad: muralla (polígono), puertas (en la muralla), plaza, calles que no salen por
# una puerta (`ends`), agua y los edificios que son lugares del juego, con su estilo.
TOWNS = {
    'demo_roca_alta': {
        'walls': [(0.18, 0.20), (0.45, 0.10), (0.78, 0.14), (0.90, 0.42), (0.82, 0.80), (0.50, 0.90),
                  (0.20, 0.78), (0.10, 0.45)],
        'gates': [(0.50, 0.90), (0.10, 0.45), (0.90, 0.42)],
        'plaza': (0.48, 0.52),
        'buildings': {'demo_castillo_roca_alta': 'castle', 'demo_taberna_yunque': 'house',
                      'demo_forja': 'forge'},
        'houses': 300, 'lanes': 12, 'rocks': True,
    },
    'demo_puerto_salobre': {
        'sea': [(0.70, -0.1), (1.1, -0.1), (1.1, 1.1), (0.62, 1.1), (0.66, 0.70), (0.60, 0.45),
                (0.68, 0.20)],
        'walls': [(0.62, 0.14), (0.32, 0.10), (0.12, 0.40), (0.18, 0.80), (0.56, 0.88), (0.58, 0.68),
                  (0.54, 0.45), (0.60, 0.22)],
        'gates': [(0.12, 0.40), (0.32, 0.10), (0.18, 0.80)],
        'ends': [(0.56, 0.45)],
        'plaza': (0.36, 0.34),
        'buildings': {'demo_muelles': 'docks', 'demo_taberna_ancla': 'house', 'demo_faro': 'tower'},
        'houses': 240, 'lanes': 9,
    },
    'demo_puente_viejo': {
        'river': [(0.42, -0.1), (0.46, 0.30), (0.40, 0.60), (0.46, 1.1)],
        'walls': [(0.20, 0.14), (0.70, 0.10), (0.86, 0.30), (0.88, 0.66), (0.62, 0.90), (0.26, 0.86),
                  (0.12, 0.50)],
        'gates': [(0.12, 0.50), (0.62, 0.90), (0.86, 0.30)],
        'plaza': (0.62, 0.46),
        'buildings': {'demo_posada_puente': 'house', 'demo_mercado': 'market', 'demo_templo': 'temple'},
        'houses': 280, 'lanes': 10,
    },
}

# Planos de edificios por dentro: estancias (con su detalle), puertas entre ellas y la de entrada.
PLANS = {
    'demo_castillo_roca_alta': {
        'rooms': {'demo_patio_armas': 'yard', 'demo_sala_trono': 'columns', 'demo_mazmorra': 'cells'},
        'doors': [(a, b) for a, b, _minutes in DOORS],
        'entrance': 'demo_patio_armas',
    },
}

# --- Imágenes ----------------------------------------------------------------------------------

# Mapas: clave → (título, cómo se dibuja). Los títulos son únicos entre los mapas.
MAPS = {
    'peninsula': ('Mapa de la península (demo)', ('region', None)),
    'norte': ('Mapa del Reino del Norte (demo)', ('region', 'norte')),
    'oeste': ('Mapa del Reino del Oeste (demo)', ('region', 'oeste')),
    'este': ('Mapa del Reino del Este (demo)', ('region', 'este')),
    'sur': ('Mapa del Reino del Sur (demo)', ('region', 'sur')),
    'roca_alta': ('Plano de Roca Alta (demo)', ('town', 'demo_roca_alta')),
    'puerto': ('Plano de Puerto Salobre (demo)', ('town', 'demo_puerto_salobre')),
    'puente': ('Plano de Puente Viejo (demo)', ('town', 'demo_puente_viejo')),
    'castillo': ('Plano del castillo de Roca Alta (demo)', ('plan', 'demo_castillo_roca_alta')),
}

# Ilustraciones: clave → título. Se dibujan con `maps.illustration(clave)`.
ILLUSTRATIONS = {
    'town': 'Ciudad amurallada (demo)',
    'bridge': 'Ciudad del puente (demo)',
    'port': 'Puerto de mar (demo)',
    'mountain': 'Montañas (demo)',
    'forest': 'Bosque (demo)',
    'ruins': 'Torre en ruinas (demo)',
    'cliffs': 'Acantilados (demo)',
    'fields': 'Campos y viñas (demo)',
    'tavern': 'Taberna por dentro (demo)',
    'hall': 'Gran salón (demo)',
    'cellar': 'Sótano y mazmorra (demo)',
}

# Iconos de los objetos: los del prototipo (static/imgs/items). Clave → (título, archivo).
ICONS = {
    'sword': ('Icono de arma (demo)', 'sword.webp'),
    'armor': ('Icono de armadura (demo)', 'armor.webp'),
    'cloak': ('Icono de ropa (demo)', 'cloak.webp'),
    'potion': ('Icono de frasco (demo)', 'potion.webp'),
    'rope': ('Icono de cuerda (demo)', 'rope.webp'),
    'torch': ('Icono de luz (demo)', 'torch.webp'),
    'coins': ('Icono de tesoro (demo)', 'coins.webp'),
}

# --- Lugares -----------------------------------------------------------------------------------

# En orden: cada lugar después del suyo de fuera. `map`: clave de MAPS (mapa propio); `image`:
# clave de ILLUSTRATIONS; `zone`: la de ZONES, o la de su símbolo en el mapa del reino (`marker`), o
# la del reino en la península (`kingdom`). `entry`: minutos para entrar o salir.
PLACES = [
    dict(slug='demo_eldoria', kind='region', parent=None, map='peninsula',
         name='Eldoria (demo)', name_en='Eldoria (demo)',
         description='Una península de cuatro reinos entre montañas y mar.',
         description_en='A peninsula of four kingdoms between mountains and sea.'),

    # --- Reino del Norte
    dict(slug='demo_reino_norte', kind='kingdom', parent='demo_eldoria', map='norte', kingdom='norte', order=1,
         name='Reino del Norte', name_en='Northern Kingdom',
         description='Tierra de montañas, minas y fortalezas de piedra gris.',
         description_en='A land of mountains, mines and grey stone fortresses.'),
    dict(slug='demo_roca_alta', kind='settlement', parent='demo_reino_norte', map='roca_alta', image='town',
         marker=True, entry=20, order=1,
         name='Roca Alta', name_en='Highrock',
         description='Una ciudad amurallada sobre un risco. Las calles suben en cuesta hacia el castillo y '
                     'huele a carbón de las forjas.',
         description_en='A walled city on a crag. The streets climb steeply towards the castle and the air '
                        'smells of coal from the forges.'),
    dict(slug='demo_taberna_yunque', kind='structure', parent='demo_roca_alta', image='tavern', entry=3, order=1,
         name='Taberna del Yunque', name_en='The Anvil Tavern',
         description='Mesas largas de roble, mineros cubiertos de polvo y un fuego que nunca se apaga.',
         description_en='Long oak tables, dust-covered miners and a fire that never goes out.'),
    dict(slug='demo_forja', kind='structure', parent='demo_roca_alta', entry=3, order=2,
         name='Forja de Roca Alta', name_en='Highrock Forge',
         description='El calor del horno llena el taller. De las paredes cuelgan espadas, escudos y cotas a '
                     'medio terminar.',
         description_en='The heat of the furnace fills the workshop. Swords, shields and half-finished mail '
                        'hang from the walls.'),
    dict(slug='demo_castillo_roca_alta', kind='structure', parent='demo_roca_alta', map='castillo', image='hall',
         entry=8, order=3,
         name='Castillo de Roca Alta', name_en='Highrock Castle',
         description='Murallas gruesas, estandartes gastados por el viento y guardias que no sonríen.',
         description_en='Thick walls, wind-worn banners and guards who do not smile.'),
    dict(slug='demo_patio_armas', kind='room', parent='demo_castillo_roca_alta', entry=2, order=1,
         name='Patio de armas', name_en='Training yard',
         description='Un patio empedrado con dianas de paja y soldados que se entrenan con espadas romas.',
         description_en='A cobbled yard with straw targets and soldiers training with blunt swords.'),
    dict(slug='demo_sala_trono', kind='room', parent='demo_castillo_roca_alta', entry=4, order=2,
         name='Sala del trono', name_en='Throne room',
         description='Columnas de piedra, una alfombra roja hasta el trono vacío y un silencio que pesa.',
         description_en='Stone columns, a red carpet up to the empty throne and a heavy silence.'),
    dict(slug='demo_mazmorra', kind='room', parent='demo_castillo_roca_alta', image='cellar', entry=4, order=3,
         name='Mazmorra', name_en='Dungeon',
         description='Celdas húmedas a la luz de una antorcha. Algo gotea en la oscuridad.',
         description_en='Damp cells in the light of a single torch. Something drips in the dark.'),
    dict(slug='demo_paso_montana', kind='wilderness', parent='demo_reino_norte', image='mountain', marker=True,
         order=2,
         name='Paso de montaña', name_en='Mountain pass',
         description='Un sendero estrecho entre picos nevados. El viento silba y las piedras se sueltan bajo '
                     'los pies.',
         description_en='A narrow trail between snowy peaks. The wind whistles and stones slip underfoot.'),
    dict(slug='demo_minas', kind='wilderness', parent='demo_reino_norte', image='cellar', marker=True, order=3,
         name='Minas abandonadas', name_en='Abandoned mines',
         description='Galerías apuntaladas con vigas podridas. Hay vagonetas volcadas y herramientas '
                     'oxidadas por el suelo.',
         description_en='Tunnels propped up with rotten beams. Overturned carts and rusty tools lie on the '
                        'ground.'),

    # --- Reino del Oeste
    dict(slug='demo_reino_oeste', kind='kingdom', parent='demo_eldoria', map='oeste', kingdom='oeste', order=2,
         name='Reino del Oeste', name_en='Western Kingdom',
         description='Bosques antiguos y aldeas de leñadores.',
         description_en='Ancient forests and woodcutter villages.'),
    dict(slug='demo_bosque_hondo', kind='wilderness', parent='demo_reino_oeste', image='forest', marker=True,
         order=1,
         name='Bosque Hondo', name_en='Deepwood',
         description='Árboles tan altos que apenas deja pasar la luz. Se oyen ramas que crujen y, de lejos, '
                     'aullidos.',
         description_en='Trees so tall they barely let the light through. Branches creak and, far away, '
                        'something howls.'),
    dict(slug='demo_ruinas_torre', kind='structure', parent='demo_bosque_hondo', image='ruins', entry=15,
         order=1,
         name='Ruinas de la torre', name_en='Ruined tower',
         description='Una torre de piedra partida por la mitad, cubierta de hiedra. La escalera baja a un '
                     'sótano.',
         description_en='A stone tower split in half and covered in ivy. A stairway leads down to a cellar.'),
    dict(slug='demo_sotano_torre', kind='room', parent='demo_ruinas_torre', image='cellar', entry=2, order=1,
         name='Sótano de la torre', name_en='Tower cellar',
         description='Un sótano frío con estanterías caídas y marcas de garras en la puerta.',
         description_en='A cold cellar with fallen shelves and claw marks on the door.'),
    dict(slug='demo_campamento', kind='settlement', parent='demo_reino_oeste', image='forest', marker=True,
         entry=5, order=2,
         name='Campamento de leñadores', name_en='Woodcutters’ camp',
         description='Unas cabañas, troncos apilados y el olor de la resina. Los leñadores no se fían de '
                     'los forasteros.',
         description_en='A few huts, stacked logs and the smell of resin. The woodcutters do not trust '
                        'strangers.'),

    # --- Reino del Este
    dict(slug='demo_reino_este', kind='kingdom', parent='demo_eldoria', map='este', kingdom='este', order=3,
         name='Reino del Este', name_en='Eastern Kingdom',
         description='Costa de puertos, faros y acantilados.',
         description_en='A coast of harbours, lighthouses and cliffs.'),
    dict(slug='demo_puerto_salobre', kind='settlement', parent='demo_reino_este', map='puerto', image='port',
         marker=True, entry=15, order=1,
         name='Puerto Salobre', name_en='Saltmarsh Harbour',
         description='Gaviotas, redes tendidas al sol y barcos de todas partes. En el puerto se habla en '
                     'cinco lenguas.',
         description_en='Gulls, nets drying in the sun and ships from everywhere. Five languages are spoken '
                        'on the docks.'),
    dict(slug='demo_muelles', kind='structure', parent='demo_puerto_salobre', entry=5, order=1,
         name='Muelles', name_en='Docks',
         description='Tablones mojados, cajas y barriles. Los estibadores cargan un barco mientras un '
                     'capataz grita.',
         description_en='Wet planks, crates and barrels. Dockhands load a ship while a foreman shouts.'),
    dict(slug='demo_taberna_ancla', kind='structure', parent='demo_puerto_salobre', image='tavern', entry=3,
         order=2,
         name='Taberna del Ancla', name_en='The Anchor Tavern',
         description='Marineros que cantan, mesas pegajosas y un ancla enorme colgada del techo.',
         description_en='Singing sailors, sticky tables and a huge anchor hanging from the ceiling.'),
    dict(slug='demo_faro', kind='structure', parent='demo_puerto_salobre', entry=10, order=3,
         name='Faro', name_en='Lighthouse',
         description='Una torre blanca en la punta del espigón. Desde arriba se ve toda la costa.',
         description_en='A white tower at the end of the breakwater. From the top you can see the whole '
                        'coast.'),
    dict(slug='demo_acantilados', kind='wilderness', parent='demo_reino_este', image='cliffs', marker=True,
         order=2,
         name='Acantilados', name_en='Cliffs',
         description='Paredes de roca sobre un mar que golpea con fuerza. Hay nidos de gaviota y cuevas '
                     'abajo.',
         description_en='Rock walls over a sea that pounds hard. There are gull nests and caves below.'),

    # --- Reino del Sur
    dict(slug='demo_reino_sur', kind='kingdom', parent='demo_eldoria', map='sur', kingdom='sur', order=4,
         name='Reino del Sur', name_en='Southern Kingdom',
         description='Llanuras de trigo, viñas y ríos lentos.',
         description_en='Wheat plains, vineyards and slow rivers.'),
    dict(slug='demo_puente_viejo', kind='settlement', parent='demo_reino_sur', map='puente', image='bridge',
         marker=True, entry=15, order=1,
         name='Puente Viejo', name_en='Oldbridge',
         description='Una ciudad partida por el río y unida por un puente de piedra muy antiguo. Hay '
                     'mercado todos los días.',
         description_en='A town split by the river and joined by a very old stone bridge. There is a market '
                        'every day.'),
    dict(slug='demo_posada_puente', kind='structure', parent='demo_puente_viejo', image='tavern', entry=3,
         order=1,
         name='Posada del Puente', name_en='The Bridge Inn',
         description='Una posada cálida junto al puente. Huele a guiso y a leña, y los viajeros comparten '
                     'noticias del camino.',
         description_en='A warm inn by the bridge. It smells of stew and firewood, and travellers share news '
                        'from the road.'),
    dict(slug='demo_habitacion', kind='room', parent='demo_posada_puente', entry=1, order=1,
         name='Habitación alquilada', name_en='Rented room',
         description='Una cama estrecha, un arcón con cerradura y una ventana que da al río.',
         description_en='A narrow bed, a chest with a lock and a window over the river.'),
    dict(slug='demo_mercado', kind='structure', parent='demo_puente_viejo', image='fields', entry=3, order=2,
         name='Mercado', name_en='Market',
         description='Puestos de lona de colores, gritos de vendedores y carros de fruta. Aquí se compra de '
                     'todo.',
         description_en='Colourful canvas stalls, shouting vendors and fruit carts. Everything is for sale '
                        'here.'),
    dict(slug='demo_templo', kind='structure', parent='demo_puente_viejo', image='hall', entry=3, order=3,
         name='Templo', name_en='Temple',
         description='Un templo sencillo y luminoso. Huele a incienso y se oye un canto suave.',
         description_en='A simple, bright temple. It smells of incense and a soft chant can be heard.'),
    dict(slug='demo_aldea_molino', kind='settlement', parent='demo_reino_sur', image='fields', marker=True,
         entry=5, order=2,
         name='Aldea del Molino', name_en='Millbrook',
         description='Casas bajas alrededor de un molino de agua. Los niños persiguen gallinas por la calle.',
         description_en='Low houses around a watermill. Children chase chickens down the street.'),
    dict(slug='demo_vinedos', kind='wilderness', parent='demo_reino_sur', image='fields', marker=True, order=3,
         name='Viñedos', name_en='Vineyards',
         description='Hileras de viñas bajo el sol y una casa de labranza con lagar.',
         description_en='Rows of vines under the sun and a farmhouse with a wine press.'),
]

# --- Objetos -----------------------------------------------------------------------------------

# (clave, nombre, nombre en inglés, tipo, mecánica, valor en mc, icono, descripción, descripción en inglés).
# Valores de DEMOSTRACIÓN. Las armas, armaduras y escudos usan la mecánica del manual (`base`).
ITEMS = [
    ('demo_espada_guardia', 'Espada de la guardia', 'Guard’s sword', 'weapon', 'espada_larga', 1800, 'sword',
     'Una espada larga con el emblema de Roca Alta en el pomo.',
     'A longsword with the emblem of Highrock on the pommel.'),
    ('demo_hacha_minero', 'Hacha de minero', 'Miner’s axe', 'weapon', 'hacha_1_mano', 1200, 'sword',
     'Un hacha corta y pesada, mellada de partir roca.', 'A short, heavy axe, notched from splitting rock.'),
    ('demo_arco_cazador', 'Arco de cazador', 'Hunter’s bow', 'weapon', 'arco_corto', 1600, 'sword',
     'Un arco corto de tejo, cómodo entre los árboles.', 'A short yew bow, handy among the trees.'),
    ('demo_daga_plata', 'Daga de plata', 'Silver dagger', 'weapon', 'daga', 1500, 'sword',
     'Una daga con la hoja bañada en plata.', 'A dagger with a silver-plated blade.'),
    ('demo_arpon', 'Arpón', 'Harpoon', 'weapon', 'lanza', 700, 'sword',
     'Un arpón de pescador con la punta dentada.', 'A fisherman’s harpoon with a barbed tip.'),
    ('demo_baston_roble', 'Bastón de roble', 'Oak staff', 'weapon', 'baston', 40, 'sword',
     'Un bastón recto y duro, bueno para el camino.', 'A straight, hard staff, good for the road.'),
    ('demo_cota_guardia', 'Cota de la guardia', 'Guard’s mail', 'armor', 'malla', 11000, 'armor',
     'Una cota de mallas con sobreveste gris.', 'A mail shirt with a grey surcoat.'),
    ('demo_jubon', 'Jubón acolchado', 'Padded doublet', 'armor', 'tela', 150, 'cloak',
     'Un jubón grueso de lana acolchada.', 'A thick doublet of padded wool.'),
    ('demo_coraza_cuero', 'Coraza de cuero hervido', 'Boiled leather cuirass', 'armor', 'cuero', 1200, 'armor',
     'Cuero endurecido, con correas nuevas.', 'Hardened leather with new straps.'),
    ('demo_escudo_blason', 'Escudo con blasón', 'Crested shield', 'shield', 'mediano', 2400, 'armor',
     'Un escudo mediano pintado con una torre gris.', 'A medium shield painted with a grey tower.'),
    ('demo_rodela', 'Rodela', 'Buckler', 'shield', 'pequeno', 900, 'armor',
     'Un escudo redondo y pequeño, de madera y hierro.', 'A small round shield of wood and iron.'),
    ('demo_farol', 'Farol de aceite', 'Oil lantern', 'gear', '', 300, 'torch',
     'Un farol de latón con cristal.', 'A brass lantern with a glass pane.'),
    ('demo_mapa_comarca', 'Mapa de la comarca', 'Map of the shire', 'gear', '', 500, 'rope',
     'Un mapa dibujado a mano con caminos y aldeas.', 'A hand-drawn map with roads and villages.'),
    ('demo_red_pesca', 'Red de pesca', 'Fishing net', 'gear', '', 200, 'rope',
     'Una red remendada que huele a mar.', 'A patched net that smells of the sea.'),
    ('demo_pico', 'Pico de minero', 'Miner’s pick', 'gear', '', 400, 'sword',
     'Un pico de hierro con el mango gastado.', 'An iron pick with a worn handle.'),
    ('demo_tienda_campana', 'Tienda de campaña', 'Tent', 'gear', '', 1000, 'cloak',
     'Una tienda de lona para dos personas.', 'A canvas tent for two.'),
    ('demo_pan', 'Hogaza de pan', 'Loaf of bread', 'consumable', '', 5, 'coins',
     'Pan de centeno recién hecho.', 'Freshly baked rye bread.'),
    ('demo_vino', 'Jarra de vino', 'Jug of wine', 'consumable', '', 30, 'potion',
     'Vino tinto de los viñedos del sur.', 'Red wine from the southern vineyards.'),
    ('demo_pescado_seco', 'Pescado seco', 'Dried fish', 'consumable', '', 20, 'coins',
     'Bacalao salado, envuelto en tela.', 'Salted cod, wrapped in cloth.'),
    ('demo_hierbas', 'Hierbas curativas', 'Healing herbs', 'consumable', '', 250, 'potion',
     'Un manojo de hierbas para vendar heridas.', 'A bundle of herbs for dressing wounds.'),
    ('demo_aceite', 'Frasco de aceite', 'Flask of oil', 'consumable', '', 10, 'potion',
     'Aceite para el farol.', 'Oil for the lantern.'),
    ('demo_anillo_plata', 'Anillo de plata', 'Silver ring', 'treasure', '', 2500, 'coins',
     'Un anillo liso con una inscripción gastada.', 'A plain ring with a worn inscription.'),
    ('demo_gema_azul', 'Gema azul', 'Blue gem', 'treasure', '', 5000, 'coins',
     'Una piedra azul tallada que brilla a la luz.', 'A cut blue stone that sparkles in the light.'),
    ('demo_copa_bronce', 'Copa de bronce', 'Bronze goblet', 'treasure', '', 800, 'coins',
     'Una copa labrada con hojas de vid.', 'A goblet engraved with vine leaves.'),
    ('demo_moneda_antigua', 'Moneda antigua', 'Ancient coin', 'treasure', '', 300, 'coins',
     'Una moneda de un reino que ya no existe.', 'A coin from a kingdom that no longer exists.'),
]

# --- Tiendas -----------------------------------------------------------------------------------

# (clave, lugar, compra, nombre, nombre en inglés, descripción, descripción en inglés, artículos).
# Artículos: (objeto, precio en mc o None = su valor, existencias o None = sin límite). Pueden ser
# del catálogo del manual (`espada_larga`…) o de la demo (`demo_…`).
SHOPS = [
    ('demo_tienda_forja', 'demo_forja', True, 'Mostrador de la forja', 'Forge counter',
     'Armas y armaduras hechas aquí mismo.', 'Weapons and armour made right here.',
     [('espada_larga', None, 3), ('hacha_1_mano', None, 3), ('maza', None, 2), ('lanza', None, 4),
      ('armadura_malla', None, 1), ('armadura_placas', 16000, 1), ('escudo_mediano', None, 2),
      ('escudo_grande', None, 1), ('demo_espada_guardia', 2000, 1), ('demo_cota_guardia', None, 1),
      ('demo_escudo_blason', None, 1), ('demo_hacha_minero', None, 2)]),
    ('demo_barra_yunque', 'demo_taberna_yunque', False, 'Barra del Yunque', 'Anvil bar',
     'Comida caliente y bebida para los mineros.', 'Hot food and drink for the miners.',
     [('demo_vino', 40, None), ('demo_pan', 8, None), ('raciones', None, None)]),
    ('demo_puesto_mercado', 'demo_mercado', True, 'Puesto de suministros', 'Supplies stall',
     'Todo lo que hace falta para el camino.', 'Everything you need for the road.',
     [('demo_farol', None, None), ('demo_aceite', None, None), ('cuerda', None, None), ('mochila', None, None),
      ('manta', None, None), ('antorcha', None, None), ('raciones', None, None), ('cantimplora', None, None),
      ('demo_mapa_comarca', None, 2), ('demo_hierbas', None, 5), ('demo_tienda_campana', None, 1)]),
    ('demo_joyero_mercado', 'demo_mercado', True, 'Joyero del mercado', 'Market jeweller',
     'Compra y vende joyas y objetos de valor.', 'Buys and sells jewellery and valuables.',
     [('demo_anillo_plata', 3000, 1), ('demo_copa_bronce', None, 2), ('demo_moneda_antigua', 400, 3)]),
    ('demo_ofrendas_templo', 'demo_templo', False, 'Ofrendas del templo', 'Temple offerings',
     'Hierbas y aceites a cambio de una ofrenda.', 'Herbs and oils in exchange for an offering.',
     [('demo_hierbas', 200, 3), ('demo_aceite', None, None)]),
    ('demo_lonja', 'demo_muelles', True, 'Lonja del puerto', 'Harbour fish market',
     'Pescado, redes y aparejos.', 'Fish, nets and tackle.',
     [('demo_pescado_seco', None, None), ('demo_red_pesca', None, 3), ('demo_arpon', None, 2),
      ('cuerda', None, None), ('garfio', None, 2)]),
    ('demo_barra_ancla', 'demo_taberna_ancla', False, 'Barra del Ancla', 'Anchor bar',
     'Vino aguado y pescado frito.', 'Watered wine and fried fish.',
     [('demo_vino', 35, None), ('demo_pescado_seco', 25, None)]),
    ('demo_cobertizo', 'demo_campamento', False, 'Cobertizo de los leñadores', 'Woodcutters’ shed',
     'Lo que les sobra a los leñadores.', 'Whatever the woodcutters can spare.',
     [('hacha_1_mano', None, 1), ('demo_tienda_campana', 1200, 1), ('raciones', None, 6),
      ('demo_arco_cazador', None, 1)]),
    ('demo_molino', 'demo_aldea_molino', True, 'Molino', 'Mill',
     'Harina, pan y algo de grano.', 'Flour, bread and a little grain.',
     [('demo_pan', None, None), ('raciones', None, None), ('demo_baston_roble', None, 2)]),
]

# --- Escenarios --------------------------------------------------------------------------------

SCENARIOS = [
    ('demo_roca_alta', 'demo_roca_alta', 'Demo · Roca Alta', 'Demo · Highrock',
     'Empieza en una ciudad del norte, con forja, taberna y castillo.',
     'Starts in a northern city with a forge, a tavern and a castle.'),
    ('demo_puente_viejo', 'demo_posada_puente', 'Demo · Puente Viejo', 'Demo · Oldbridge',
     'Empieza en una posada, junto al mercado y el templo.',
     'Starts at an inn, next to the market and the temple.'),
    ('demo_puerto', 'demo_muelles', 'Demo · Puerto Salobre', 'Demo · Saltmarsh Harbour',
     'Empieza en los muelles de un puerto de mar.', 'Starts on the docks of a seaport.'),
    ('demo_bosque', 'demo_campamento', 'Demo · Bosque Hondo', 'Demo · Deepwood',
     'Empieza en un campamento de leñadores, a la entrada del bosque.',
     'Starts at a woodcutters’ camp at the edge of the forest.'),
]

# --- Cuentas -----------------------------------------------------------------------------------

# (usuario, idioma, es autor). El correo es <usuario>@EMAIL_DOMAIN; la contraseña la da el comando.
ACCOUNTS = [
    ('demo_jugador', 'es', False),
    ('demo_player', 'en', False),
    ('demo_autor', 'es', True),
]
AUTHOR_GROUP = 'Autores (demo)'
# Permisos del grupo de autores: todo el contenido del mundo y, en la parte «Juego» del taller,
# ver partidas, turnos y llamadas al modelo (solo lectura).
AUTHOR_PERMISSIONS = [
    f'world.{action}_{model}'
    for model in ('asset', 'place', 'route', 'item', 'shop', 'shopitem', 'scenario')
    for action in ('add', 'change', 'delete', 'view')
] + ['game.view_campaign', 'game.view_turn', 'game.view_aiinvocation']

# --- Partidas ----------------------------------------------------------------------------------

# Cada una enseña algo distinto. Campos:
#   owner, title, hero (nombre, raza, clase, elecciones raciales), scenario, place (dónde está),
#   foes (monstruos del bestiario), xp, hp ('third' = un tercio, o un número), money (mc),
#   items (objetos que se le añaden: (clave, unidades)), turns: lo que hace, en orden:
#   ('text', 'lo que escribe') o ('action', acción, {campos de la intención}).
CAMPAIGNS = [
    dict(owner='demo_jugador', title='Demo · Recién llegado',
         hero=('Brenna', 'humano', 'guerrero', ('fue', 'des')), scenario='demo_puente_viejo',
         place='demo_posada_puente',
         turns=[('text', 'Miro a mi alrededor y escucho lo que hablan los viajeros.'),
                ('text', 'Busco en la sala algo que alguien haya olvidado.')]),
    dict(owner='demo_jugador', title='Demo · Lobos en el camino',
         hero=('Lyra', 'elfo', 'explorador', ('des',)), scenario='demo_bosque', place='demo_bosque_hondo',
         foes=['lobo', 'lobo'], xp=8,
         turns=[]),
    dict(owner='demo_jugador', title='Demo · De compras',
         hero=('Tico', 'mediano', 'picaro', ()), scenario='demo_puente_viejo', place='demo_mercado',
         money=15000, items=[('demo_gema_azul', 1), ('demo_anillo_plata', 1)],
         turns=[('action', 'buy', {'item_id': 'demo_farol', 'shop_id': 'demo_puesto_mercado'}),
                ('action', 'sell', {'item_id': 'demo_gema_azul', 'shop_id': 'demo_joyero_mercado'})]),
    dict(owner='demo_jugador', title='Demo · Herido en la mina',
         hero=('Hilda', 'enano', 'clerigo', ()), scenario='demo_roca_alta', place='demo_minas', hp='third',
         turns=[]),
    dict(owner='demo_jugador', title='Demo · Al borde de la muerte',
         hero=('Pim', 'gnomo', 'mago', ()), scenario='demo_bosque', place='demo_sotano_torre', hp=-3,
         turns=[]),
    dict(owner='demo_player', title='Demo · First steps',
         hero=('Rowan', 'semielfo', 'explorador', ('men',)), scenario='demo_puerto', place='demo_muelles',
         turns=[('text', 'I look around the docks and listen to the sailors.'),
                ('text', 'I search the crates for anything useful.')]),
    dict(owner='demo_player', title='Demo · Into the castle',
         hero=('Greta', 'enano', 'guerrero', ()), scenario='demo_roca_alta', place='demo_patio_armas',
         turns=[('action', 'move', {'place_id': 'demo_sala_trono'})]),
]
