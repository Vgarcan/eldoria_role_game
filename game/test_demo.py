"""La demo (`manage.py seed_demo`, game/demo/): crea un mundo válido y partidas que el motor acepta,
se puede repetir sin duplicar nada y `--remove` borra lo suyo y nada más (docs/demo.md)."""
import shutil
import tempfile
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from game.demo import content as C
from game.demo import maps
from game.models import Campaign, Turn
from game.services import state_error
from world.models import Asset, Item, Place, Route, Scenario, Shop, ShopItem

SMALL = mock.patch.multiple(maps, SIZE=(160, 100), ILLUSTRATION_SIZE=(120, 68))


def seed(*args):
    out = StringIO()
    call_command('seed_demo', '--yes', *args, stdout=out)
    return out.getvalue()


class DemoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media = tempfile.mkdtemp()
        cls.enterClassContext(override_settings(MEDIA_ROOT=cls.media))
        cls.enterClassContext(SMALL)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(cls.media, ignore_errors=True)

    def test_crea_un_mundo_valido_y_partidas_jugables(self):
        output = seed('--password', 'clave-de-prueba')
        self.assertIn('Demo lista', output)
        self.assertNotIn('rechazado', output)
        places = Place.objects.filter(slug__startswith=C.PREFIX)
        self.assertEqual(places.count(), len(C.PLACES))
        for model in (Place, Route, Item, Shop, ShopItem, Scenario, Asset):
            for obj in model.objects.all():
                obj.full_clean()  # lo mismo que pide el taller
        for place in places.exclude(kind__in=Place.CONTAINERS):
            self.assertTrue(place.exits(), place.slug)
        self.assertEqual(Asset.objects.filter(title__endswith='(demo)').count(),
                         len(C.MAPS) + len(C.ILLUSTRATIONS) + len(C.ICONS))
        campaigns = Campaign.objects.filter(owner__username__startswith=C.PREFIX)
        self.assertEqual(campaigns.count(), len(C.CAMPAIGNS))
        for campaign in campaigns:
            self.assertIsNone(state_error(campaign), campaign.title)
            self.assertTrue(campaign.place.slug.startswith(C.PREFIX))
        self.assertFalse(Turn.objects.filter(status=Turn.Status.REJECTED).exists())
        castle = Campaign.objects.get(title='Demo · Into the castle')
        self.assertEqual(castle.place.slug, 'demo_sala_trono')  # la acción de moverse se jugó
        self.assertTrue(self.client.login(username='demo_jugador@eldoria.example.com', password='clave-de-prueba'))

    def test_se_puede_repetir_sin_duplicar_y_reset_rehace_las_partidas(self):
        seed()
        counts = [model.objects.count() for model in (Place, Route, Item, Shop, ShopItem, Asset, Campaign)]
        output = seed()
        self.assertEqual(counts, [model.objects.count() for model in (Place, Route, Item, Shop, ShopItem, Asset,
                                                                      Campaign)])
        self.assertIn('ya existe', output)
        self.assertIn('ya existía', output)  # las contraseñas no se vuelven a mostrar
        first = set(Campaign.objects.values_list('pk', flat=True))
        seed('--reset')
        self.assertFalse(first & set(Campaign.objects.values_list('pk', flat=True)))
        self.assertEqual(Campaign.objects.count(), len(C.CAMPAIGNS))

    def test_remove_borra_lo_de_la_demo_y_nada_mas(self):
        own = Item.objects.create(slug='propio', name='Propio', kind='gear', value=1)
        seed()
        output = seed('--remove')
        self.assertIn('Demo borrada', output)
        self.assertFalse(Place.objects.filter(slug__startswith=C.PREFIX).exists())
        self.assertFalse(Item.objects.filter(slug__startswith=C.PREFIX).exists())
        self.assertFalse(get_user_model().objects.filter(username__startswith=C.PREFIX).exists())
        self.assertFalse(Asset.objects.filter(title__endswith='(demo)').exists())
        self.assertTrue(Item.objects.filter(pk=own.pk).exists())
        self.assertTrue(Item.objects.filter(slug='espada_larga').exists())  # el catálogo del manual

    @override_settings(DEBUG=False)
    def test_sin_debug_pide_confirmacion(self):
        with self.assertRaisesMessage(CommandError, '--yes'):
            call_command('seed_demo', stdout=StringIO())
