"""Etapa 4a: lugar, movimiento, inventario, comercio y equipo en la partida (botones sin modelo)."""
import logging
import uuid
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.templatetags.static import static
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from engine.actions import MAX_QUANTITY, Intent
from engine.dice import FixedDice
from engine.economy import gold
from game.forms import NewCampaignForm
from game.models import Campaign, Foe, InventoryItem, Purchase, Turn
from game.scenes import DEFAULT_SCENE, SCENES
from game.services import TurnConflict, TurnError, spawn_foe, submit_action, submit_turn
from game.test_turns import ScriptedGM, make_game
from game.world_state import give_starting_pack
from world.models import Item, Place, Route, Scenario, Shop, ShopItem

User = get_user_model()


def build_world():
    """Pueblo con una posada dentro (y un almacén en ella) y un bosque a 45 minutos."""
    village = Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa', name_en='Village',
                                   description='Casas de madera.', description_en='Timber houses.')
    inn = Place.objects.create(slug='posada', kind=Place.Kind.STRUCTURE, name='Posada', parent=village,
                               entry_minutes=2)
    forest = Place.objects.create(slug='bosque', kind=Place.Kind.WILDERNESS, name='Bosque',
                                  description='Árboles muy altos.')
    Route.objects.create(origin=village, destination=forest, minutes=45)
    shop = Shop.objects.create(slug='almacen', place=inn, name='Almacén', buys=True)
    ShopItem.objects.create(shop=shop, item=Item.objects.get(slug='cuerda'))
    ShopItem.objects.create(shop=shop, item=Item.objects.get(slug='daga'), price=gold(3), stock=1)
    Scenario.objects.create(slug='villa_del_roble', start=village, name='Villa')
    return village, inn, forest, shop


class WorldGameTestCase(TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.village, self.inn, self.forest, self.shop = build_world()
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.campaign = self.new_game(self.user)

    def new_game(self, user):
        campaign = make_game(user, armor='', shield='', weapon='')  # lo que lleva puesto, del pack
        campaign.place = self.village
        campaign.save()
        hero = campaign.hero
        hero.money = gold(10)
        hero.save()
        give_starting_pack(hero)  # guerrero: espada larga, cota de mallas y escudo mediano puestos
        return campaign

    def act(self, action, campaign=None, request_id=None, revision=None, **fields):
        campaign = campaign or self.campaign
        campaign.refresh_from_db()
        return submit_action(campaign, request_id=request_id or uuid.uuid4(), intent=Intent(action, **fields),
                             expected_revision=campaign.revision if revision is None else revision,
                             dice=FixedDice([]))

    def hero(self):
        self.campaign.refresh_from_db()
        return self.campaign.hero

    def carried(self):
        return {row.item.slug: (row.quantity, row.equipped)
                for row in InventoryItem.objects.filter(hero__campaign=self.campaign).select_related('item')}


class StartTests(WorldGameTestCase):
    def form(self, **extra):
        data = {'title': 'T', 'name': 'Aria', 'race': 'enano', 'hero_class': 'guerrero', **extra}
        return NewCampaignForm(data, owner=self.user, dice=FixedDice([3] * 12 + [4] + [6, 6]))

    def test_la_partida_empieza_en_el_lugar_de_su_escenario_con_el_pack(self):
        form = self.form()
        self.assertTrue(form.is_valid(), form.errors)
        campaign = form.save()
        self.assertEqual(campaign.place, self.village)
        hero = campaign.hero
        self.assertEqual(hero.money, gold(12))
        worn = set(hero.items.filter(equipped=True).values_list('item__slug', flat=True))
        self.assertEqual(worn, {'espada_larga', 'armadura_malla', 'escudo_mediano'})
        self.assertEqual(hero.items.get(item__slug='raciones').quantity, 5)

    def test_sin_escenario_no_hay_lugar_hasta_que_se_cree(self):
        Scenario.objects.all().delete()
        form = self.form()
        self.assertTrue(form.is_valid(), form.errors)
        campaign = form.save()
        self.assertIsNone(campaign.place)
        Scenario.objects.create(slug='villa_del_roble', start=self.village, name='Villa')
        self.client.force_login(self.user)
        self.client.get(reverse('game:campaign_detail', args=[campaign.pk]))
        campaign.refresh_from_db()
        self.assertEqual(campaign.place, self.village)


class MoveTests(WorldGameTestCase):
    def test_ir_por_un_camino(self):
        turn = self.act('move', place_id='bosque')
        self.assertEqual(turn.status, Turn.Status.COMPLETE)
        self.assertEqual(turn.source, Turn.Source.ACTION)
        self.assertEqual(turn.player_text, 'Ir a Bosque')
        self.assertIn('Aria va a Bosque (45 min).', turn.narration)
        self.assertIn('Árboles muy altos.', turn.narration)  # la descripción tal como se escribió
        self.campaign.refresh_from_db()
        self.assertEqual((self.campaign.place, self.campaign.revision, self.campaign.elapsed_seconds),
                         (self.forest, 1, 45 * 60))

    def test_entrar_y_salir(self):
        self.act('move', place_id='posada')
        self.act('move', place_id='villa')
        self.campaign.refresh_from_db()
        self.assertEqual((self.campaign.place, self.campaign.elapsed_seconds), (self.village, 4 * 60))

    def test_sin_camino_no_se_mueve(self):
        self.act('move', place_id='posada')
        turn = self.act('move', place_id='bosque')  # desde la posada no hay camino al bosque
        self.assertEqual(turn.status, Turn.Status.REJECTED)
        self.assertEqual(turn.rejection_reason, 'Desde aquí no se puede ir a Bosque.')
        self.campaign.refresh_from_db()
        self.assertEqual((self.campaign.place, self.campaign.revision), (self.inn, 1))

    def test_con_enemigos_en_pie_no(self):
        Foe.objects.create(campaign=self.campaign, ref='lobo_1', monster='lobo', name='Lobo', hp=5, max_hp=5,
                           armor_class=12, attack_bonus=1, damage='1d6')
        turn = self.act('move', place_id='bosque')
        self.assertEqual(turn.status, Turn.Status.REJECTED)
        self.assertEqual(turn.rejection_reason, 'No puedes hacer eso con enemigos cerca.')

    def test_el_interprete_no_puede_mover_al_heroe(self):
        """S7: aunque el modelo proponga moverse, no se aplica (no es una acción que pueda proponer)."""
        turn = submit_turn(self.campaign, request_id=uuid.uuid4(), text='voy al bosque', expected_revision=0,
                           gm=ScriptedGM({'action': 'move', 'place_id': 'bosque'}), dice=FixedDice([]))
        self.assertEqual(turn.intent['action'], 'clarify')
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.place, self.village)


class TradeTests(WorldGameTestCase):
    def setUp(self):
        super().setUp()
        self.act('move', place_id='posada')

    def test_comprar(self):
        turn = self.act('buy', item_id='cuerda', shop_id='almacen', quantity=2)
        self.assertEqual(turn.status, Turn.Status.COMPLETE, turn.rejection_reason)
        self.assertEqual(turn.player_text, 'Comprar Cuerda (10 m) ×2')
        self.assertEqual(turn.narration, 'Aria compra Cuerda (10 m) ×2 por 2 mo.')
        self.assertEqual(self.hero().money, gold(8))
        self.assertEqual(self.carried()['cuerda'], (3, False))  # traía una del pack

    def test_las_existencias_son_de_cada_partida(self):
        self.assertEqual(self.act('buy', item_id='daga', shop_id='almacen').status, Turn.Status.COMPLETE)
        again = self.act('buy', item_id='daga', shop_id='almacen')
        self.assertEqual(again.rejection_reason, 'Solo quedan 0 de Daga.')
        self.assertEqual(Purchase.objects.get(campaign=self.campaign).quantity, 1)
        other = self.new_game(User.objects.create_user('b', 'b@example.com', 'x'))
        self.act('move', campaign=other, place_id='posada')
        self.assertEqual(self.act('buy', campaign=other, item_id='daga', shop_id='almacen').status,
                         Turn.Status.COMPLETE)

    def test_sin_dinero_suficiente(self):
        turn = self.act('buy', item_id='cuerda', shop_id='almacen', quantity=11)
        self.assertEqual(turn.rejection_reason, 'No te llega el dinero: cuesta 11 mo y llevas 10 mo.')
        self.assertEqual(self.hero().money, gold(10))

    def test_solo_con_el_comerciante_de_aqui(self):
        self.act('move', place_id='villa')
        turn = self.act('buy', item_id='cuerda', shop_id='almacen')
        self.assertEqual(turn.rejection_reason, 'Aquí no venden Cuerda (10 m).')

    def test_vender(self):
        turn = self.act('sell', item_id='cuerda', shop_id='almacen')
        self.assertEqual(turn.narration, 'Aria vende Cuerda (10 m) por 5 mp.')
        self.assertEqual(self.hero().money, gold(10) + 50)
        self.assertNotIn('cuerda', self.carried())
        torch = self.act('sell', item_id='antorcha', shop_id='almacen')
        self.assertEqual(torch.narration, 'Aria vende Antorcha por nada.')  # vale 1 mc: la mitad es 0

    def test_lo_puesto_no_se_vende(self):
        turn = self.act('sell', item_id='espada_larga', shop_id='almacen')
        self.assertEqual(turn.rejection_reason, 'Quítate Espada larga antes de venderlo.')

    def test_doble_clic_no_compra_dos_veces(self):
        request_id = uuid.uuid4()
        first = self.act('buy', item_id='cuerda', shop_id='almacen', request_id=request_id)
        second = self.act('buy', item_id='cuerda', shop_id='almacen', request_id=request_id,
                          revision=first.revision_seen)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(self.hero().money, gold(9))
        with self.assertRaises(TurnConflict):
            self.act('sell', item_id='cuerda', shop_id='almacen', request_id=request_id)

    def test_con_la_revision_vieja_se_rechaza(self):
        turn = self.act('buy', item_id='cuerda', shop_id='almacen', revision=0)
        self.assertEqual(turn.status, Turn.Status.REJECTED)
        self.assertEqual(self.hero().money, gold(10))

    @override_settings(GAME_ACTIONS_PER_MINUTE=2)
    def test_los_botones_tienen_su_propio_limite(self):
        """B7: no llaman al modelo, pero cada uno deja un turno: también tienen tope."""
        Turn.objects.update(created_at=timezone.now() - timedelta(minutes=2))  # el paseo de setUp ya no cuenta
        before = Turn.objects.count()
        request_id = uuid.uuid4()
        self.act('buy', item_id='cuerda', shop_id='almacen', request_id=request_id)
        self.act('buy', item_id='cuerda', shop_id='almacen')
        self.act('buy', item_id='cuerda', shop_id='almacen', request_id=request_id)  # doble clic: no cuenta
        with self.assertRaisesMessage(TurnError, 'demasiado rápido'):
            self.act('buy', item_id='cuerda', shop_id='almacen')
        self.assertEqual(Turn.objects.count() - before, 2)

    @override_settings(GAME_TURNS_PER_MINUTE=1)
    def test_los_botones_no_cuentan_para_el_limite_de_acciones(self):
        for _ in range(3):
            self.assertEqual(self.act('buy', item_id='cuerda', shop_id='almacen').status, Turn.Status.COMPLETE)
        self.campaign.refresh_from_db()
        turn = submit_turn(self.campaign, request_id=uuid.uuid4(), text='hola',
                           expected_revision=self.campaign.revision,
                           gm=ScriptedGM({'action': 'converse'}), dice=FixedDice([]))
        self.assertEqual(turn.status, Turn.Status.COMPLETE)


class EquipTests(WorldGameTestCase):
    def test_quitarse_el_escudo_y_empunar_el_mandoble(self):
        armor_class = self.hero().armor_class
        InventoryItem.objects.create(hero=self.hero(), item=Item.objects.get(slug='mandoble'))
        refused = self.act('equip', item_id='mandoble')
        self.assertEqual(refused.rejection_reason,
                         'Un arma a dos manos no se combina con escudo: quítate antes el escudo.')
        turn = self.act('unequip', item_id='escudo_mediano')
        self.assertEqual(turn.narration, 'Aria se cuelga Escudo mediano a la espalda.')
        self.assertEqual(self.hero().shield, '')
        self.assertEqual(self.hero().armor_class, armor_class - 2)
        turn = self.act('equip', item_id='mandoble')
        self.assertEqual(turn.narration, 'Aria empuña Mandoble.')
        hero = self.hero()
        self.assertEqual(hero.weapon, 'mandoble')
        self.assertEqual(str(hero.attack.damage.with_modifier(0)), '1d12')
        self.assertEqual(self.carried()['espada_larga'], (1, False))
        self.assertEqual(self.carried()['mandoble'], (1, True))
        # Al revés, el consejo es quitarse el arma (E4).
        refused = self.act('equip', item_id='escudo_mediano')
        self.assertEqual(refused.rejection_reason,
                         'Con un arma a dos manos no te queda mano para el escudo: quítate antes el arma.')

    def test_el_mago_no_se_pone_la_cota(self):
        hero = self.hero()
        hero.hero_class = 'mago'
        hero.save()
        InventoryItem.objects.filter(hero=hero).update(equipped=False)  # lo que lleva puesto: nada
        turn = self.act('equip', item_id='armadura_malla')
        self.assertEqual(turn.rejection_reason, 'Tu clase (mago) no puede llevar Cota de mallas.')


class CapturingGM(ScriptedGM):
    """Guarda lo que recibe el Maestro de Juego (la escena, las acciones anteriores)."""

    def __init__(self, intent):
        super().__init__(intent)
        self.interpreted, self.narrated = [], []

    def interpret(self, context, text):
        self.interpreted.append(context)
        return super().interpret(context, text)

    def narrate(self, context):
        self.narrated.append(context)
        return super().narrate(context)


class NarratorSceneTests(WorldGameTestCase):
    """v8: el Maestro de Juego sabe dónde está el héroe y qué acaba de pasar (antes no recibía nada
    del lugar y a cada pregunta contestaba que no ocurría nada)."""

    def say(self, text, intent=None, dice=()):
        gm = CapturingGM(intent or {'action': 'converse'})
        self.campaign.refresh_from_db()
        turn = submit_turn(self.campaign, request_id=uuid.uuid4(), text=text,
                           expected_revision=self.campaign.revision, gm=gm, dice=FixedDice(list(dice)))
        return turn, gm

    def test_el_narrador_ve_el_lugar_sus_caminos_y_la_descripcion(self):
        turn, gm = self.say('¿dónde estamos?')
        scene = gm.narrated[0].scene
        self.assertEqual((scene.place, scene.inside, scene.description), ('Villa', '', 'Casas de madera.'))
        self.assertEqual(sorted(scene.exits), ['Bosque', 'Posada'])
        self.assertEqual((scene.shops, scene.foes, scene.recent), ((), (), ()))
        self.assertIn('Aria está en Villa. Casas de madera. Desde aquí se puede ir a', turn.narration)

    def test_dentro_de_un_lugar_ve_el_de_fuera_y_sus_comerciantes(self):
        moved = self.act('move', place_id='posada')
        _, gm = self.say('¿qué hay aquí?')
        scene = gm.narrated[0].scene
        self.assertEqual((scene.place, scene.inside, scene.shops), ('Posada', 'Villa', ('Almacén',)))
        self.assertEqual(scene.exits, ('Villa',))
        self.assertEqual(scene.recent, (('Ir a Posada', moved.narration),))

    def test_ve_los_enemigos_a_la_vista_con_su_numero(self):
        spawn_foe(self.campaign, 'lobo')
        spawn_foe(self.campaign, 'lobo')
        _, gm = self.say('¿cuántos hay?')
        self.assertEqual(gm.narrated[0].scene.foes, ('Lobo 1', 'Lobo 2'))

    def test_en_el_idioma_del_jugador(self):
        self.user.language = 'en'
        self.user.save()
        _, gm = self.say('where are we?')
        scene = gm.narrated[0].scene
        self.assertEqual((scene.place, scene.description), ('Village', 'Timber houses.'))
        self.assertIn('Posada', scene.exits)  # sin nombre en inglés: el que hay

    def test_lo_ultimo_que_paso_son_los_tres_turnos_anteriores_en_orden(self):
        for text in ('uno', 'dos', 'tres', 'cuatro'):
            self.say(text)
        turn, gm = self.say('cinco')
        recent = gm.narrated[0].scene.recent
        self.assertEqual([said for said, _ in recent], ['dos', 'tres', 'cuatro'])  # no el turno que se narra
        self.assertTrue(all(told.startswith('Aria está en Villa') for _, told in recent))

    def test_los_rechazados_no_cuentan(self):
        self.say('descanso', {'action': 'rest'})  # ya está descansado: se rechaza
        _, gm = self.say('hola')
        self.assertEqual(gm.narrated[0].scene.recent, ())

    def test_sin_lugar_no_hay_escena(self):
        self.campaign.place = None
        self.campaign.save()
        turn, gm = self.say('hola')
        self.assertEqual(gm.narrated[0].scene.place, '')
        self.assertEqual(turn.narration, 'Aria lo piensa y no ocurre nada que cambie la situación.')

    def test_el_interprete_ve_lo_que_escribio_antes_y_no_los_botones(self):
        searched, _ = self.say('busco huellas', {'action': 'skill_check', 'skill': 'rastrear', 'difficulty': 15},
                               dice=(5, 5))
        self.assertEqual(searched.status, Turn.Status.COMPLETE)
        self.act('move', place_id='posada')
        _, gm = self.say('otra vez')
        self.assertEqual(gm.interpreted[0].recent,
                         (('busco huellas', {'action': 'skill_check', 'skill': 'rastrear', 'difficulty': 15}),))


@override_settings(LANGUAGE_CODE='es')
class WorldViewTests(WorldGameTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)
        self.page = reverse('game:campaign_detail', args=[self.campaign.pk])

    def post_action(self, campaign=None, **data):
        campaign = campaign or self.campaign
        campaign.refresh_from_db()
        payload = {'revision': campaign.revision, 'request_id': str(uuid.uuid4()), **data}
        return self.client.post(reverse('game:world_action', args=[campaign.pk]), payload)

    def test_la_partida_muestra_lugar_caminos_y_bolsa(self):
        html = self.client.get(self.page).content.decode()
        self.assertIn('Villa', html)
        self.assertIn('Casas de madera.', html)
        self.assertIn('value="bosque"', html)  # botón «Ir» al bosque
        self.assertIn('45 min', html)
        self.assertIn('10 mo', html)  # dinero
        self.assertIn('Cota de mallas', html)

    def test_moverse_desde_el_boton(self):
        response = self.post_action(action='move', place='bosque')
        self.assertRedirects(response, self.page)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.place, self.forest)
        self.assertContains(self.client.get(self.page), 'Árboles muy altos.')

    def test_la_escena_del_chat_es_el_lugar_donde_esta(self):
        self.assertEqual(self.client.get(self.page).context['scene_name'], 'Villa')
        self.post_action(action='move', place='posada')
        response = self.client.get(self.page)
        self.assertEqual(response.context['scene_name'], 'Posada')
        # Sin ilustración en el lugar ni fuera de él, la del escenario.
        self.assertEqual(response.context['scene_image'], static(SCENES[DEFAULT_SCENE].image))

    def test_la_tienda_solo_donde_esta(self):
        shop_url = reverse('game:shop', args=[self.campaign.pk, 'almacen'])
        self.assertEqual(self.client.get(shop_url).status_code, 404)
        self.post_action(action='move', place='posada')
        html = self.client.get(shop_url).content.decode()
        self.assertIn('Daga', html)
        self.assertIn('queda 1', html)
        response = self.post_action(action='buy', item='cuerda', shop='almacen', quantity='1', next=shop_url)
        self.assertRedirects(response, shop_url, fetch_redirect_response=False)  # sin gastar el aviso
        self.assertContains(self.client.get(shop_url), 'Aria compra Cuerda (10 m) por 1 mo.')  # aviso

    def test_el_tope_de_unidades_es_el_del_reglamento(self):
        """F4: los campos de unidades no pasan del tope y, si llega más, se dice cuál es."""
        shop_url = reverse('game:shop', args=[self.campaign.pk, 'almacen'])
        self.post_action(action='move', place='posada')
        InventoryItem.objects.filter(hero=self.hero(), item__slug='antorcha').update(quantity=MAX_QUANTITY + 50)
        html = self.client.get(shop_url).content.decode()
        for field, limit in (('buy-cuerda', MAX_QUANTITY), ('buy-daga', 1), ('sell-antorcha', MAX_QUANTITY)):
            with self.subTest(field=field):
                self.assertRegex(html, rf'id="{field}"[^>]*\bmax="{limit}"')
        moves = Turn.objects.filter(campaign=self.campaign).count()
        self.post_action(action='sell', item='antorcha', shop='almacen', quantity=str(MAX_QUANTITY + 1), next=shop_url)
        self.assertContains(self.client.get(shop_url), f'De 1 a {MAX_QUANTITY} unidades de una vez.')
        self.assertEqual(Turn.objects.filter(campaign=self.campaign).count(), moves)

    def test_los_botones_desactivados_dicen_por_que_a_la_vista(self):
        """F3: en el móvil no hay ratón; el motivo se lee junto al botón y lo anuncia el lector."""
        shop_url = reverse('game:shop', args=[self.campaign.pk, 'almacen'])
        self.post_action(action='move', place='posada')
        hero = self.hero()
        hero.money = gold(2)  # la daga cuesta 3 mo
        hero.save()
        html = self.client.get(shop_url).content.decode()
        self.assertIn('id="why-buy-daga">Te falta 1 mo</span>', html)
        self.assertRegex(html, r'disabled aria-describedby="why-buy-daga"')
        self.assertNotIn('why-buy-cuerda', html)  # la cuerda sí se puede comprar
        self.assertIn('id="why-sell-espada_larga">Quítatelo antes de venderlo</span>', html)
        self.assertRegex(html, r'disabled aria-describedby="why-sell-espada_larga"')
        self.assertNotRegex(html, r'<button(?=[^>]*\sdisabled)[^>]*\stitle=')  # ya no se esconde en un title

        hero.money = gold(10)
        hero.save()
        self.post_action(action='buy', item='daga', shop='almacen', quantity='1', next=shop_url)
        self.assertContains(self.client.get(shop_url), 'id="why-buy-daga">Agotado</span>')

        page = self.client.get(self.page).content.decode()
        self.assertNotIn('why-exits', page)
        self.assertNotIn('why-equip', page)
        spawn_foe(self.campaign, 'lobo')
        page = self.client.get(self.page).content.decode()
        self.assertIn('No puedes irte con enemigos cerca', page)
        self.assertIn('No puedes cambiarte de equipo con enemigos cerca', page)
        self.assertIn('disabled aria-describedby="why-exits"', page)
        self.assertIn('disabled aria-describedby="why-equip"', page)

    def test_no_se_vuelve_a_otro_sitio(self):
        response = self.post_action(action='move', place='bosque', next='https://malicioso.example/')
        self.assertRedirects(response, self.page)

    def test_peticion_mal_formada(self):
        response = self.post_action(action='buy', item='cuerda')  # falta la tienda
        self.assertRedirects(response, self.page)
        self.assertFalse(Turn.objects.filter(campaign=self.campaign).exists())
        self.assertEqual(self.post_action(action='attack', place='bosque').status_code, 302)
        self.assertFalse(Turn.objects.filter(campaign=self.campaign).exists())

    def test_la_partida_de_otro_no_existe(self):
        other = self.new_game(User.objects.create_user('b', 'b@example.com', 'x'))
        response = self.post_action(campaign=other, action='move', place='bosque')
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.client.get(reverse('game:shop', args=[other.pk, 'almacen'])).status_code, 404)
        other.refresh_from_db()
        self.assertEqual(other.place, self.village)

    def test_en_ingles(self):
        self.user.language = 'en'
        self.user.save()
        html = self.client.get(self.page, HTTP_ACCEPT_LANGUAGE='en').content.decode()
        self.assertIn('Village', html)
        self.assertIn('Chain mail', html)
        self.assertIn('10 gp', html)
        turn = self.act('move', place_id='bosque')
        self.assertEqual(turn.player_text, 'Go to Bosque')
        self.assertIn('Aria goes to Bosque (45 min).', turn.narration)

    def test_partida_antigua_sin_inventario_ni_lugar(self):
        Scenario.objects.all().delete()
        campaign = make_game(self.user, armor='', shield='', weapon='')
        response = self.client.get(reverse('game:campaign_detail', args=[campaign.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Tu bolsa está vacía')
        self.assertIsNone(Campaign.objects.get(pk=campaign.pk).place)


class WorldAdminTests(WorldGameTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(User.objects.create_superuser('admin', 'admin@example.com', 'x'))
        self.act('buy', item_id='cuerda', shop_id='almacen')

    def test_las_pantallas_del_mundo_y_del_inventario_abren(self):
        for model in ('world_place', 'world_route', 'world_asset', 'world_item', 'world_shop', 'world_scenario',
                      'game_campaign', 'game_inventoryitem', 'game_purchase', 'game_turn'):
            with self.subTest(model=model):
                self.assertEqual(self.client.get(reverse(f'admin:{model}_changelist')).status_code, 200)
        page = self.client.get(reverse('admin:world_place_change', args=[self.inn.pk]))
        self.assertContains(page, 'Sin mapa')  # vista previa: la posada no tiene zona ni el pueblo mapa

    def test_el_inventario_y_las_compras_solo_se_consultan(self):
        row = InventoryItem.objects.filter(hero=self.hero()).first()
        self.assertEqual(self.client.get(reverse('admin:game_inventoryitem_add')).status_code, 403)
        self.assertEqual(self.client.post(reverse('admin:game_inventoryitem_delete', args=[row.pk]),
                                          {'post': 'yes'}).status_code, 403)
        self.assertTrue(InventoryItem.objects.filter(pk=row.pk).exists())
        self.assertEqual(self.client.get(reverse('admin:game_purchase_add')).status_code, 403)
