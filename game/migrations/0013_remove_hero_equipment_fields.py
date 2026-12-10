"""Lo que lleva puesto el héroe ya solo lo dice su inventario (E2): se quitan sus campos de equipo.
Va aparte de la 0012 (datos) para que cada una sea su propia transacción en PostgreSQL."""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('game', '0012_inventory_matches_equipment'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='hero',
            name='armor',
        ),
        migrations.RemoveField(
            model_name='hero',
            name='shield',
        ),
        migrations.RemoveField(
            model_name='hero',
            name='weapon',
        ),
    ]
