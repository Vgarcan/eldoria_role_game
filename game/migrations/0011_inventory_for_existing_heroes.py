"""Los héroes creados antes del inventario reciben su pack de inicio y dinero.

Lo que llevan puesto (armor, shield, weapon) queda marcado en el inventario. Como dinero,
11 mo: la media de las 2d10 mo del pack (las partidas nuevas las tiran).
"""
from django.db import migrations

from engine.catalog import COMMON_PACK, STARTER_PACKS

STARTING_MONEY = 11 * 100  # en monedas de cobre


def give_packs(apps, schema_editor):
    Hero = apps.get_model('game', 'Hero')
    InventoryItem = apps.get_model('game', 'InventoryItem')
    Item = apps.get_model('world', 'Item')
    items = {item.slug: item for item in Item.objects.all()}
    by_base = {(item.kind, item.base): item for item in Item.objects.exclude(base='').order_by('id')}
    for hero in Hero.objects.filter(items__isnull=True):
        worn = {'armor': hero.armor, 'shield': hero.shield, 'weapon': hero.weapon}
        quantities = {}
        for slug, quantity in (*STARTER_PACKS.get(hero.hero_class, ()), *COMMON_PACK):
            if slug in items:
                quantities[slug] = quantities.get(slug, 0) + quantity
        equipped = set()
        for slot, base in worn.items():
            if not base:
                continue
            match = next((slug for slug in quantities if items[slug].kind == slot and items[slug].base == base), None)
            if match is None and (slot, base) in by_base:  # lo que lleva no venía en su pack
                match = by_base[slot, base].slug
                quantities.setdefault(match, 1)
            if match is not None:
                equipped.add(match)
        InventoryItem.objects.bulk_create(
            InventoryItem(hero=hero, item=items[slug], quantity=quantity, equipped=slug in equipped)
            for slug, quantity in quantities.items())
        if hero.money == 0:
            hero.money = STARTING_MONEY
            hero.save(update_fields=['money'])


class Migration(migrations.Migration):
    dependencies = [('game', '0010_world_inventory_and_place')]
    operations = [migrations.RunPython(give_packs, migrations.RunPython.noop)]
