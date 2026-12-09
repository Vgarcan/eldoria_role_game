from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from .models import Campaign, Hero

User = get_user_model()


def make_campaign(owner, title='Aventura', hero_name='Thalion'):
    campaign = Campaign.objects.create(owner=owner, title=title)
    Hero.objects.create(campaign=campaign, name=hero_name, race='elfo', hero_class='explorador', hp=16, max_hp=16)
    return campaign


class ModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('a', 'a@example.com', 'x')

    def test_valores_iniciales(self):
        campaign = make_campaign(self.user)
        self.assertEqual(campaign.revision, 0)
        self.assertEqual(campaign.scenario, 'villa_del_roble')
        self.assertEqual(campaign.hero.hp, campaign.hero.max_hp)

    def test_salud_no_puede_superar_el_maximo(self):
        hero = make_campaign(self.user).hero
        hero.hp = hero.max_hp + 1
        with self.assertRaises(IntegrityError), transaction.atomic():
            hero.save()

    def test_el_heroe_puede_estar_a_pv_negativos_hasta_menos_10(self):
        hero = make_campaign(self.user).hero
        hero.hp = -10
        hero.save()
        self.assertTrue(hero.is_down and hero.is_dead)
        hero.hp = -11
        with self.assertRaises(IntegrityError), transaction.atomic():
            hero.save()

    def test_nivel_maximo_20(self):
        hero = make_campaign(self.user).hero
        hero.level = 21
        with self.assertRaises(IntegrityError), transaction.atomic():
            hero.save()

    def test_atributos_del_motor(self):
        hero = make_campaign(self.user).hero
        self.assertEqual((hero.attributes.fue, hero.attributes.des, hero.attributes.men), (10, 10, 10))

    def test_nivel_minimo_1(self):
        hero = make_campaign(self.user).hero
        hero.level = 0
        with self.assertRaises(IntegrityError), transaction.atomic():
            hero.save()

    def test_un_heroe_por_partida(self):
        campaign = make_campaign(self.user)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Hero.objects.create(campaign=campaign, name='Otro', race='enano', hero_class='guerrero')

    def test_borrar_usuario_borra_sus_partidas(self):
        make_campaign(self.user)
        self.user.delete()
        self.assertEqual(Campaign.objects.count(), 0)
        self.assertEqual(Hero.objects.count(), 0)


class AccessTests(TestCase):
    def setUp(self):
        self.a = User.objects.create_user('a', 'a@example.com', 'x')
        self.b = User.objects.create_user('b', 'b@example.com', 'x')
        self.camp_a = make_campaign(self.a, 'Partida de A', 'HeroeA')
        self.camp_b = make_campaign(self.b, 'Partida de B', 'HeroeB')

    def test_anonimo_redirige_al_login(self):
        urls = [
            reverse('game:campaign_list'),
            reverse('game:campaign_create'),
            reverse('game:campaign_detail', args=[self.camp_a.pk]),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse('account_login'), response.url)

    def test_listado_solo_muestra_partidas_propias(self):
        self.client.force_login(self.a)
        response = self.client.get(reverse('game:campaign_list'))
        self.assertContains(response, 'Partida de A')
        self.assertNotContains(response, 'Partida de B')

    def test_detalle_de_otro_usuario_es_404(self):
        self.client.force_login(self.a)
        response = self.client.get(reverse('game:campaign_detail', args=[self.camp_b.pk]))
        self.assertEqual(response.status_code, 404)

    def test_detalle_propio(self):
        self.client.force_login(self.a)
        response = self.client.get(reverse('game:campaign_detail', args=[self.camp_a.pk]))
        self.assertContains(response, 'HeroeA')
        self.assertNotContains(response, 'HeroeB')


class CreateCampaignTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.client.force_login(self.user)
        self.url = reverse('game:campaign_create')

    def post(self, **extra):
        data = {'title': 'Los cazadores', 'name': 'Thalion', 'race': 'enano', 'hero_class': 'guerrero'}
        data.update(extra)
        return self.client.post(self.url, data)

    def test_crea_partida_y_heroe_del_usuario(self):
        response = self.post()
        campaign = Campaign.objects.get()
        self.assertRedirects(response, reverse('game:campaign_detail', args=[campaign.pk]))
        self.assertEqual(campaign.owner, self.user)
        self.assertEqual(campaign.hero.name, 'Thalion')

    def test_el_heroe_cumple_las_reglas_iniciales(self):
        self.post()
        hero = Campaign.objects.get().hero
        self.assertEqual(hero.level, 1)
        self.assertEqual(hero.hp, hero.max_hp)
        # PV = FUE (con bono racial) + 1d6
        self.assertTrue(hero.strength + 1 <= hero.hp <= hero.strength + 6)
        self.assertEqual(hero.skill_points, 4)
        self.assertEqual(hero.max_mp, 0)  # el guerrero no lanza hechizos

    def test_tiradas_deterministas_con_dados_inyectados(self):
        from engine.dice import FixedDice

        from .forms import NewCampaignForm
        # tres tiradas 4d6 sin el menor: (1,1,1,6)=8, (6,6,6,1)=18, (3,3,3,2)=9 ; PV: 1d6=4 ; dinero: 2d10=7+5 mo
        dice = FixedDice([1, 1, 1, 6, 6, 6, 6, 1, 3, 3, 3, 2, 4, 7, 5])
        form = NewCampaignForm(
            {'title': 'T', 'name': 'Mago', 'race': 'gnomo', 'hero_class': 'mago'},
            owner=self.user, dice=dice,
        )
        self.assertTrue(form.is_valid(), form.errors)
        hero = form.save() and Campaign.objects.get().hero
        # mago: MEN=18, DES=9, FUE=8 ; gnomo: +1 DES, +1 MEN
        self.assertEqual((hero.strength, hero.dexterity, hero.mind), (8, 10, 19))
        self.assertEqual(hero.max_hp, 8 + 4)
        self.assertEqual(hero.max_mp, 19 + 4 * 1)  # MEN 19 + bono(+4) x nivel 1
        self.assertEqual(hero.money, 12 * 100)  # 12 mo, en monedas de cobre
        # Pack Mago: bastón (puesto), túnica (armadura de tela, puesta) y ballesta ligera, más lo común.
        worn = set(hero.items.filter(equipped=True).values_list('item__slug', flat=True))
        self.assertEqual(worn, {'baston', 'armadura_tela'})
        self.assertTrue(hero.items.filter(item__slug='ballesta_ligera', equipped=False).exists())
        self.assertEqual(hero.items.get(item__slug='antorcha').quantity, 3)
        self.assertEqual(dice.remaining, 0)

    def test_elecciones_raciales(self):
        self.assertEqual(self.post(race='humano').status_code, 200)  # faltan dos atributos
        self.assertEqual(Campaign.objects.count(), 0)
        self.assertEqual(self.post(race='humano', race_choice_1='fue', race_choice_2='fue').status_code, 200)
        self.assertEqual(self.post(race='elfo', race_choice_1='fue').status_code, 200)
        self.assertEqual(Campaign.objects.count(), 0)
        self.assertEqual(self.post(race='elfo', race_choice_1='men').status_code, 302)

    def test_raza_o_clase_fuera_del_catalogo(self):
        self.assertEqual(self.post(race='dragon').status_code, 200)
        self.assertEqual(self.post(hero_class='bardo').status_code, 200)
        self.assertEqual(Campaign.objects.count(), 0)

    def test_formulario_invalido_no_crea_nada(self):
        response = self.client.post(self.url, {'title': 'x'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Campaign.objects.count(), 0)
        self.assertEqual(Hero.objects.count(), 0)

    def test_no_se_pueden_inyectar_atributos_ni_propietario(self):
        other = User.objects.create_user('b', 'b@example.com', 'x')
        self.post(owner=other.pk, strength=99, hp=999, level=20)
        hero = Campaign.objects.get().hero
        self.assertEqual(Campaign.objects.get().owner, self.user)
        self.assertLess(hero.strength, 30)
        self.assertEqual(hero.level, 1)
        self.assertLess(hero.hp, 50)

    def test_la_ficha_muestra_raza_y_clase_legibles(self):
        self.post()
        campaign = Campaign.objects.get()
        response = self.client.get(reverse('game:campaign_detail', args=[campaign.pk]))
        self.assertContains(response, 'Enano guerrero')


class EquipmentAndEngineBridgeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.client.force_login(self.user)

    def create(self, hero_class='guerrero'):
        self.client.post(reverse('game:campaign_create'), {
            'title': 'T', 'name': 'N', 'race': 'enano', 'hero_class': hero_class,
        })
        return Campaign.objects.get().hero

    def test_el_heroe_nace_con_el_kit_de_su_clase(self):
        hero = self.create('guerrero')
        self.assertEqual((hero.armor, hero.shield, hero.weapon), ('malla', 'mediano', 'espada_larga'))
        self.assertEqual(hero.armor_class, 10 + hero.attributes.des_bonus + 5 + 2)

    def test_mago_sin_escudo_y_con_baston(self):
        hero = self.create('mago')
        self.assertEqual((hero.armor, hero.shield, hero.weapon), ('tela', '', 'baston'))

    def test_sin_arma_se_pelea(self):
        hero = make_campaign(self.user, 'Otra').hero
        self.assertEqual(hero.weapon_def.key, 'pelea')

    def test_to_combatant_refleja_al_heroe(self):
        hero = self.create('guerrero')
        c = hero.to_combatant()
        self.assertEqual((c.name, c.hp, c.max_hp, c.dies_at), (hero.name, hero.hp, hero.max_hp, -10))
        self.assertEqual(c.armor_class, hero.armor_class)
        self.assertEqual(c.attack_bonus, hero.attack.attack_bonus)

    def test_to_combatant_con_pv_negativos(self):
        hero = self.create()
        hero.hp = -3
        c = hero.to_combatant()
        self.assertTrue(c.is_down)
        self.assertFalse(c.is_dead)


class SkillPointsViewTests(TestCase):
    def setUp(self):
        self.a = User.objects.create_user('a', 'a@example.com', 'x')
        self.b = User.objects.create_user('b', 'b@example.com', 'x')
        self.campaign = make_campaign(self.a)
        self.hero = self.campaign.hero
        self.hero.skill_points = 4
        self.hero.save()
        self.url = reverse('game:hero_skills', args=[self.campaign.pk])
        self.client.force_login(self.a)

    def test_la_pantalla_muestra_las_24_habilidades(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'Sigilo')
        self.assertContains(response, 'Trampas/Cerraduras')
        self.assertEqual(len(response.context['rows']), 24)

    def test_repartir_puntos(self):
        response = self.client.post(self.url, {'sigilo': 3, 'buscar': 1})
        self.assertRedirects(response, reverse('game:campaign_detail', args=[self.campaign.pk]))
        self.hero.refresh_from_db()
        self.assertEqual(self.hero.skills, {'sigilo': 3, 'buscar': 1})
        self.assertEqual(self.hero.skill_points, 0)

    def test_no_se_pueden_gastar_mas_puntos_de_los_que_hay(self):
        response = self.client.post(self.url, {'sigilo': 3, 'buscar': 2})
        self.assertEqual(response.status_code, 200)
        self.hero.refresh_from_db()
        self.assertEqual((self.hero.skills, self.hero.skill_points), ({}, 4))

    def test_rechaza_negativos_y_envio_vacio(self):
        for data in ({'sigilo': -1}, {}):
            with self.subTest(data=data):
                self.assertEqual(self.client.post(self.url, data).status_code, 200)
        self.hero.refresh_from_db()
        self.assertEqual(self.hero.skill_points, 4)

    def test_los_puntos_se_acumulan_entre_envios(self):
        self.client.post(self.url, {'sigilo': 2})
        self.client.post(self.url, {'sigilo': 1, 'atletismo': 1})
        self.hero.refresh_from_db()
        self.assertEqual(self.hero.skills, {'sigilo': 3, 'atletismo': 1})
        self.assertEqual(self.hero.skill_points, 0)

    def test_la_ficha_muestra_el_bono_de_las_habilidades(self):
        self.client.post(self.url, {'sigilo': 2})
        response = self.client.get(reverse('game:campaign_detail', args=[self.campaign.pk]))
        bono = 2 + self.hero.attributes.des_bonus
        self.assertContains(response, f'Sigilo {bono:+d}')

    def test_otro_usuario_recibe_404_y_anonimo_va_al_login(self):
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url, {'sigilo': 1}).status_code, 404)
        self.client.logout()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('account_login'), response.url)
