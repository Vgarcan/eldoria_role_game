"""Catálogo inicial de objetos: el equipo del manual y lo que traen sus packs de inicio.

Armas, armaduras y escudos con el precio del manual (mo × 100 = mc). El bastón cuesta «1 mp».
Los objetos de aventura de los packs (mochila, cuerda…) no tienen precio en el manual: los
valores son PROVISIONALES y se cambian en el administrador (docs/reglas_aventuras_epicas.md).
Las claves no se deben cambiar: los packs de inicio (engine.catalog.STARTER_PACKS) las usan.
"""
from django.db import migrations

GOLD, SILVER = 100, 10

# (clave, nombre, nombre en inglés, tipo, base, valor en mc)
ITEMS = [
    ('daga', 'Daga', 'Dagger', 'weapon', 'daga', 2 * GOLD),
    ('baston', 'Bastón', 'Staff', 'weapon', 'baston', 1 * SILVER),
    ('espada_corta', 'Espada corta', 'Short sword', 'weapon', 'espada_corta', 10 * GOLD),
    ('espada_larga', 'Espada larga', 'Longsword', 'weapon', 'espada_larga', 15 * GOLD),
    ('mandoble', 'Mandoble', 'Greatsword', 'weapon', 'mandoble', 50 * GOLD),
    ('dardo', 'Dardo', 'Dart', 'weapon', 'dardo', 1 * GOLD),
    ('arco_corto', 'Arco corto', 'Shortbow', 'weapon', 'arco_corto', 15 * GOLD),
    ('arco_largo', 'Arco largo', 'Longbow', 'weapon', 'arco_largo', 30 * GOLD),
    ('ballesta_ligera', 'Ballesta ligera', 'Light crossbow', 'weapon', 'ballesta_ligera', 35 * GOLD),
    ('ballesta', 'Ballesta', 'Crossbow', 'weapon', 'ballesta', 50 * GOLD),
    ('maza', 'Maza', 'Mace', 'weapon', 'maza', 12 * GOLD),
    ('lanza', 'Lanza', 'Spear', 'weapon', 'lanza', 6 * GOLD),
    ('mangual', 'Mangual', 'Flail', 'weapon', 'mangual', 5 * GOLD),
    ('hacha_1_mano', 'Hacha de una mano', 'One-handed axe', 'weapon', 'hacha_1_mano', 15 * GOLD),
    ('hacha_2_manos', 'Hacha de dos manos', 'Two-handed axe', 'weapon', 'hacha_2_manos', 50 * GOLD),
    ('armadura_tela', 'Armadura de tela', 'Cloth armor', 'armor', 'tela', 1 * GOLD),
    ('armadura_cuero', 'Armadura de cuero', 'Leather armor', 'armor', 'cuero', 10 * GOLD),
    ('armadura_malla', 'Cota de mallas', 'Chain mail', 'armor', 'malla', 100 * GOLD),
    ('armadura_placas', 'Armadura de placas', 'Plate armor', 'armor', 'placas', 150 * GOLD),
    ('escudo_pequeno', 'Escudo pequeño', 'Small shield', 'shield', 'pequeno', 10 * GOLD),
    ('escudo_mediano', 'Escudo mediano', 'Medium shield', 'shield', 'mediano', 20 * GOLD),
    ('escudo_grande', 'Escudo grande', 'Large shield', 'shield', 'grande', 30 * GOLD),
    # Objetos de aventura de los packs de inicio: valores PROVISIONALES.
    ('mochila', 'Mochila', 'Backpack', 'gear', '', 2 * GOLD),
    ('manta', 'Manta', 'Blanket', 'gear', '', 5 * SILVER),
    ('antorcha', 'Antorcha', 'Torch', 'gear', '', 1),
    ('yesca_pedernal', 'Yesca y pedernal', 'Flint and tinder', 'gear', '', 5 * SILVER),
    ('cuerda', 'Cuerda (10 m)', 'Rope (10 m)', 'gear', '', 1 * GOLD),
    ('cantimplora', 'Cantimplora', 'Waterskin', 'gear', '', 2 * SILVER),
    ('raciones', 'Ración de viaje (1 día)', 'Travel ration (1 day)', 'consumable', '', 5 * SILVER),
    ('ganzuas', 'Ganzúas', 'Lockpicks', 'gear', '', 25 * GOLD),
    ('garfio', 'Garfio', 'Grappling hook', 'gear', '', 2 * GOLD),
]


def seed(apps, schema_editor):
    Item = apps.get_model('world', 'Item')
    for slug, name, name_en, kind, base, value in ITEMS:
        Item.objects.get_or_create(slug=slug, defaults={
            'name': name, 'name_en': name_en, 'kind': kind, 'base': base, 'value': value,
        })


def unseed(apps, schema_editor):
    apps.get_model('world', 'Item').objects.filter(slug__in=[row[0] for row in ITEMS]).delete()


class Migration(migrations.Migration):
    dependencies = [('world', '0001_initial')]
    operations = [migrations.RunPython(seed, unseed)]
