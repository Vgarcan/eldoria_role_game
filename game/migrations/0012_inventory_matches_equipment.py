"""Antes de quitar `Hero.armor/shield/weapon`, el inventario pasa a decir lo mismo (E2).

Hasta ahora el combate usaba esos campos y la bolsa, `InventoryItem.equipped`. Si alguna vez no
coincidían (editando el héroe en el admin), manda lo que usaba el combate:

- Lo que el héroe lleva según sus campos queda puesto en el inventario. Si no tiene ese objeto,
  recibe uno del catálogo con esa mecánica. Si el catálogo no tiene ninguno, se queda sin él.
- Lo demás de ese hueco, y los objetos puestos que no se pueden llevar puestos, se quitan.

Hacia atrás, los campos se rellenan con lo que haya puesto en el inventario.
"""
from django.db import migrations

SLOTS = ('armor', 'shield', 'weapon')


def match_inventory(apps, schema_editor):
    Hero = apps.get_model('game', 'Hero')
    InventoryItem = apps.get_model('game', 'InventoryItem')
    Item = apps.get_model('world', 'Item')
    by_base = {}
    for item in Item.objects.exclude(base='').order_by('id'):
        by_base.setdefault((item.kind, item.base), item)  # el primero del catálogo, como la 0011
    for hero in Hero.objects.all():
        rows = list(InventoryItem.objects.filter(hero=hero).select_related('item'))
        for row in rows:
            if row.equipped and row.item.kind not in SLOTS:
                row.equipped = False
                row.save(update_fields=['equipped'])
        for slot in SLOTS:
            base = getattr(hero, slot)
            in_slot = [row for row in rows if row.item.kind == slot]
            target = next((row for row in in_slot if base and row.item.base == base and row.equipped), None)
            target = target or next((row for row in in_slot if base and row.item.base == base), None)
            if base and target is None and (slot, base) in by_base:
                target = InventoryItem.objects.create(hero=hero, item=by_base[slot, base], quantity=1)
                in_slot.append(target)
            for row in in_slot:
                worn = target is not None and row.pk == target.pk
                if row.equipped != worn:
                    row.equipped = worn
                    row.save(update_fields=['equipped'])


def fill_fields(apps, schema_editor):
    Hero = apps.get_model('game', 'Hero')
    InventoryItem = apps.get_model('game', 'InventoryItem')
    for hero in Hero.objects.all():
        worn = {row.item.kind: row.item.base for row in
                InventoryItem.objects.filter(hero=hero, equipped=True).select_related('item')}
        for slot in SLOTS:
            setattr(hero, slot, worn.get(slot, ''))
        hero.save(update_fields=list(SLOTS))


class Migration(migrations.Migration):
    dependencies = [
        ('game', '0011_inventory_for_existing_heroes'),
        ('world', '0002_catalogo_inicial'),
    ]
    operations = [migrations.RunPython(match_inventory, fill_fields)]
