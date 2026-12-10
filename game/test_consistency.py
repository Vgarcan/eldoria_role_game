"""Segunda auditoría, punto 2: una sola fuente para el equipo puesto (E2), objetos que no se pueden
cambiar si están en juego (E1), estados que el motor no admite (E3) y un admin de partidas que no
las deja incoherentes (B11)."""
import logging
import uuid

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from engine.dice import FixedDice
from game.models import Campaign, Foe, Hero, InventoryItem
from game.services import BROKEN_STATE, spawn_foe, submit_turn
from game.test_turns import ScriptedGM, make_game
from world.models import Item

User = get_user_model()


class NoModelGM(ScriptedGM):
    """Falla si se le llama: el turno tenía que rechazarse antes de gastar el modelo."""

    def interpret(self, context, text):
        raise AssertionError('No debía llamarse al modelo')


def admin_form_data(response):
    """Los datos que enviaría el formulario del admin tal como se ha pintado (partida, héroe y enemigos)."""
    forms = [response.context['adminform'].form]
    data = {}
    for inline in response.context['inline_admin_formsets']:
        management = inline.formset.management_form
        data.update({management.add_prefix(name): management[name].value() for name in management.fields})
        forms += inline.formset.forms
    for form in forms:
        for name in form.fields:
            value = form[name].value()
            if value is True:
                value = 'on'
            if value is not None and value is not False:  # ojo: 0 == False, y los 0 sí se envían
                data[form.add_prefix(name)] = value
    return data


class SingleSourceTests(TestCase):
    """E2: lo que lleva puesto lo dice su inventario; no hay otro sitio que se pueda desincronizar."""

    def setUp(self):
        self.campaign = make_game(User.objects.create_user('a', 'a@example.com', 'x'))

    def test_el_equipo_sale_del_inventario(self):
        hero = self.campaign.hero
        self.assertEqual((hero.armor, hero.shield, hero.weapon), ('malla', 'mediano', 'espada_larga'))
        self.assertEqual(hero.to_state().loadout, hero.loadout)
        armor_class = hero.armor_class
        InventoryItem.objects.filter(hero=hero, item__kind='shield').update(equipped=False)
        hero.refresh_from_db()
        self.assertEqual(hero.shield, '')
        self.assertEqual(hero.armor_class, armor_class - 2)

    def test_el_heroe_ya_no_tiene_campos_de_equipo(self):
        field_names = {f.name for f in Hero._meta.get_fields()}
        self.assertFalse(field_names & {'armor', 'shield', 'weapon'})


class LockedItemTests(TestCase):
    """E1: el tipo y la mecánica de un objeto que alguien lleva puesto no se cambian."""

    def setUp(self):
        hero = make_game(User.objects.create_user('a', 'a@example.com', 'x'), weapon='').hero
        self.sword = Item.objects.create(slug='espada_de_aldric', name='Espada de Aldric', kind='weapon',
                                         base='espada_larga', value=1500)
        self.row = InventoryItem.objects.create(hero=hero, item=self.sword, equipped=True)

    def test_puesto_no_cambia_de_tipo_ni_de_mecanica(self):
        for change in ({'kind': 'treasure', 'base': ''}, {'base': 'mandoble'}):
            item = Item.objects.get(pk=self.sword.pk)
            for field, value in change.items():
                setattr(item, field, value)
            with self.subTest(change=change), self.assertRaises(ValidationError) as error:
                item.full_clean()
            self.assertIn('Lo llevan puesto 1 héroe(s)', error.exception.message_dict['kind'][0])

    def test_sin_ponerselo_nadie_si_se_puede_cambiar(self):
        self.row.equipped = False
        self.row.save()
        self.sword.base = 'mandoble'
        self.sword.full_clean()
        self.sword.name = 'Otro nombre'  # el nombre y el valor siempre se pueden cambiar
        self.sword.value = 2000
        self.sword.full_clean()


class BrokenStateTests(TestCase):
    """E1 y E3: datos que el motor no admite (cambiados sin el admin) rechazan el turno con un aviso
    claro antes de llamar al modelo, y la página de la partida se sigue viendo."""

    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.campaign = make_game(self.user)

    def turn(self):
        self.campaign.refresh_from_db()
        return submit_turn(self.campaign, request_id=uuid.uuid4(), text='busco huellas',
                           expected_revision=self.campaign.revision, gm=NoModelGM(), dice=FixedDice([]))

    def assert_rejected_before_the_model(self):
        turn = self.turn()
        self.assertEqual(turn.rejection_reason, str(BROKEN_STATE))
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('game:campaign_detail', args=[self.campaign.pk])).status_code, 200)

    def test_px_que_ya_dan_el_nivel_siguiente(self):
        Hero.objects.filter(campaign=self.campaign).update(xp=10)
        self.assert_rejected_before_the_model()

    def test_enemigo_con_un_dano_que_no_son_dados(self):
        spawn_foe(self.campaign, 'lobo')
        Foe.objects.filter(campaign=self.campaign).update(damage='mucho')
        self.assert_rejected_before_the_model()

    def test_objeto_puesto_que_ya_no_se_puede_llevar(self):
        Item.objects.filter(slug='espada_larga').update(kind='treasure', base='')  # sin pasar por el admin
        self.assert_rejected_before_the_model()


class CampaignAdminTests(TestCase):
    """B11: el admin de partidas no puede dejarlas incoherentes."""

    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.campaign = make_game(self.user)
        self.client.force_login(User.objects.create_superuser('admin', 'admin@example.com', 'x'))
        self.url = reverse('admin:game_campaign_change', args=[self.campaign.pk])

    def test_la_ficha_no_deja_tocar_el_equipo_ni_la_revision(self):
        page = self.client.get(self.url)
        self.assertNotContains(page, 'name="hero-0-shield"')
        self.assertNotContains(page, 'name="revision"')

    def test_guardar_sube_la_revision(self):
        data = admin_form_data(self.client.get(self.url))
        data['hero-0-hp'] = 10
        self.assertEqual(self.client.post(self.url, data).status_code, 302)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.revision, 1)  # una pantalla abierta antes ya no puede actuar
        self.assertEqual(self.campaign.hero.hp, 10)

    def test_si_se_juega_mientras_se_edita_avisa_en_vez_de_pisarlo(self):
        data = admin_form_data(self.client.get(self.url))
        data['hero-0-hp'] = 10
        spawn_foe(self.campaign, 'lobo')  # cambia la partida: sube la revisión
        response = self.client.post(self.url, data)
        self.assertContains(response, 'Se ha jugado en esta partida mientras la editabas.')
        self.assertEqual(Hero.objects.get(campaign=self.campaign).hp, 20)

    def test_un_heroe_que_el_motor_no_admite_no_se_guarda(self):
        data = admin_form_data(self.client.get(self.url))
        data['hero-0-xp'] = 10  # en el nivel 1, con 10 PX ya habría subido
        response = self.client.post(self.url, data)
        self.assertContains(response, 'El motor no admite este héroe')
        self.assertEqual(Hero.objects.get(campaign=self.campaign).xp, 0)

    def test_un_enemigo_con_un_dano_que_no_son_dados_no_se_guarda(self):
        with self.assertRaises(ValidationError) as error:
            Foe(campaign=self.campaign, ref='lobo_1', monster='lobo', name='Lobo', hp=5, max_hp=5,
                armor_class=12, attack_bonus=1, damage='mucho').full_clean()
        self.assertIn('damage', error.exception.message_dict)

    def test_una_partida_nueva_exige_heroe(self):
        add = reverse('admin:game_campaign_add')
        data = admin_form_data(self.client.get(add))
        data.update({'owner': self.user.pk, 'title': 'Sin héroe', 'scenario': 'villa_del_roble'})
        self.assertEqual(self.client.post(add, data).status_code, 200)
        self.assertFalse(Campaign.objects.filter(title='Sin héroe').exists())

    def test_una_partida_sin_heroe_no_rompe_las_paginas(self):
        orphan = Campaign.objects.create(owner=self.user, title='Huérfana')
        self.client.force_login(self.user)
        for name in ('game:campaign_list', 'accounts:profile'):
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, 'Huérfana')
        self.assertEqual(self.client.get(reverse('game:campaign_detail', args=[orphan.pk])).status_code, 404)


class EquipmentMigrationTests(TransactionTestCase):
    """Migración 0012: antes de quitar los campos del héroe, su inventario pasa a decir lo mismo (manda
    lo que usaba el combate)."""

    before = [('game', '0011_inventory_for_existing_heroes'), ('world', '0002_catalogo_inicial')]
    after = [('game', '0013_remove_hero_equipment_fields')]

    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    def tearDown(self):
        self.migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())

    def test_el_inventario_queda_como_lo_que_usaba_el_combate(self):
        old = self.migrate(self.before)
        user = old.get_model('accounts', 'User').objects.create(username='a', email='a@example.com')
        campaign = old.get_model('game', 'Campaign').objects.create(owner_id=user.pk, title='T')
        hero = old.get_model('game', 'Hero').objects.create(
            campaign=campaign, name='Aria', race='humano', hero_class='guerrero', hp=20, max_hp=20,
            armor='malla', shield='mediano', weapon='espada_larga')
        Item = old.get_model('world', 'Item')
        Inventory = old.get_model('game', 'InventoryItem')
        # Desincronizado: la bolsa dice espada corta y cuerda «puestas», y no tiene ni escudo ni cota.
        Inventory.objects.create(hero=hero, item=Item.objects.get(slug='espada_larga'))
        Inventory.objects.create(hero=hero, item=Item.objects.get(slug='espada_corta'), equipped=True)
        Inventory.objects.create(hero=hero, item=Item.objects.get(slug='cuerda'), equipped=True)

        new = self.migrate(self.after)
        rows = new.get_model('game', 'InventoryItem').objects.filter(hero_id=hero.pk).select_related('item')
        self.assertEqual({r.item.slug: r.equipped for r in rows}, {
            'espada_larga': True, 'espada_corta': False, 'cuerda': False,
            'armadura_malla': True, 'escudo_mediano': True,  # los recibe del catálogo
        })
