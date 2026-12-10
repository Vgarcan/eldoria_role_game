import logging
import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from engine.dice import FixedDice
from game.models import AIInvocation, Campaign, Foe, Hero, InventoryItem, Turn
from game.services import (
    FALLBACK_CLARIFICATION,
    TurnConflict,
    TurnError,
    narrate_turn,
    spawn_foe,
    submit_turn,
)
from narrator.fake import FakeGameMaster
from world.models import Item

User = get_user_model()


class ScriptedGM(FakeGameMaster):
    """Maestro de juego de pruebas: devuelve lo que se le indique."""

    def __init__(self, intent=None, interpret_error=None, narrate_error=None):
        self.intent, self.interpret_error, self.narrate_error = intent, interpret_error, narrate_error
        self.narrate_calls = 0

    def interpret(self, context, text):
        if self.interpret_error:
            raise self.interpret_error
        return self.intent

    def narrate(self, context):
        self.narrate_calls += 1
        if self.narrate_error:
            raise self.narrate_error
        return super().narrate(context)


def make_game(user, *, armor='malla', shield='mediano', weapon='espada_larga', **hero_kw):
    """Partida con Aria, guerrera con cota de mallas, escudo mediano y espada larga puestos (en su
    inventario, que es lo que dice qué lleva). `armor=''`, etc.: sin ese objeto."""
    campaign = Campaign.objects.create(owner=user, title='Aventura')
    hero_defaults = dict(
        campaign=campaign, name='Aria', race='humano', hero_class='guerrero', hp=20, max_hp=20,
        strength=14, dexterity=12, mind=10,
    )
    hero_defaults.update(hero_kw)
    equip(Hero.objects.create(**hero_defaults), armor=armor, shield=shield, weapon=weapon)
    return campaign


def equip(hero, **worn):
    """Le pone al héroe, por hueco, un objeto del catálogo con esa mecánica del reglamento."""
    for slot, base in worn.items():
        if base:
            item = Item.objects.filter(kind=slot, base=base).order_by('id').first()
            InventoryItem.objects.create(hero=hero, item=item, equipped=True)
    hero.forget_loadout()


ATTACK = {'action': 'attack', 'target_id': 'lobo_1'}
# Héroe de prueba: FUE 14, DES 12, guerrero nivel 1 → CA 18 (10+1+5+2), ataque +4.
# Al empezar un combate se tira la iniciativa: héroe 10+10+1 = 21, lobo 1+1 = 2 → el héroe va primero.
HERO_FIRST = [10, 10, 1, 1]


class TurnServiceTests(TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)  # los fallos simulados del modelo se registran a propósito
        self.addCleanup(logging.disable, logging.NOTSET)
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.campaign = make_game(self.user)

    def submit(self, text='ataco', *, gm=None, dice=None, request_id=None, revision=None):
        return submit_turn(
            self.campaign, request_id=request_id or uuid.uuid4(), text=text,
            expected_revision=self.campaign.revision if revision is None else revision,
            gm=gm or FakeGameMaster(), dice=dice or FixedDice([1, 1] * 5),
        )

    # ------------------------------------------------------------ casos felices
    def test_conversar_no_cambia_el_estado_ni_la_revision(self):
        turn = self.submit('hola a todos')
        self.assertEqual(turn.status, Turn.Status.COMPLETE)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.revision, 0)
        self.assertEqual(turn.events, [])

    def test_prueba_de_habilidad_registra_los_dados(self):
        turn = self.submit('busco huellas', dice=FixedDice([5, 6]))
        self.assertEqual(turn.status, Turn.Status.COMPLETE)
        ev = turn.events[0]
        self.assertEqual(ev['type'], 'skill_check')
        self.assertEqual(ev['roll']['dice'], [5, 6])
        self.assertIn('2d10', turn.narration)

    def test_atacar_sin_enemigos_pide_aclaracion(self):
        turn = self.submit('ataco')
        self.assertEqual(turn.intent['action'], 'clarify')
        self.assertEqual(turn.status, Turn.Status.COMPLETE)

    def test_combate_aplica_dano_y_sube_la_revision(self):
        spawn_foe(self.campaign, 'lobo')
        self.assertEqual(self.campaign.revision, 1)
        # héroe falla [1,1]; lobo falla [1,1]
        turn = self.submit('ataco al lobo', dice=FixedDice(HERO_FIRST + [1, 1, 1, 1]))
        self.assertEqual([e['type'] for e in turn.events], ['initiative', 'attack', 'attack'])
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.revision, 2)
        self.assertEqual(turn.revision_after, 2)

    def test_victoria_actualiza_heroe_y_enemigo(self):
        spawn_foe(self.campaign, 'lobo')
        foe = Foe.objects.get()
        foe.hp = 1
        foe.save()
        self.campaign.refresh_from_db()
        # crítico del héroe (suma 19) acaba con el lobo; luego PX 3 (sin subir de nivel)
        turn = self.submit('ataco', dice=FixedDice(HERO_FIRST + [9, 10]))
        foe.refresh_from_db()
        hero = Hero.objects.get()
        self.assertFalse(foe.active)
        self.assertEqual(hero.xp, 3)
        self.assertIn('foe_defeated', [e['type'] for e in turn.events])
        self.assertEqual(self.campaign.foes.filter(active=True).count(), 0)

    def test_subida_de_nivel_concede_puntos(self):
        Hero.objects.filter(campaign=self.campaign).update(xp=9)
        spawn_foe(self.campaign, 'lobo')
        Foe.objects.update(hp=1)
        self.campaign.refresh_from_db()
        self.submit('ataco', dice=FixedDice(HERO_FIRST + [9, 10, 4]))
        hero = Hero.objects.get()
        self.assertEqual((hero.level, hero.xp), (2, 2))
        self.assertEqual(hero.skill_points, 4)
        self.assertEqual(hero.max_hp, 20 + 4 + 2)  # 1d6=4 + FUE +2

    def test_el_heroe_derrotado_queda_caido_y_no_actua_despues(self):
        Hero.objects.filter(campaign=self.campaign).update(hp=3)
        spawn_foe(self.campaign, 'lobo')
        self.campaign.refresh_from_db()
        # el héroe falla [1,1]; el lobo hace crítico [10,10] = 7 de daño
        self.submit('ataco', dice=FixedDice(HERO_FIRST + [1, 1, 10, 10]))
        hero = Hero.objects.get()
        self.assertEqual(hero.hp, -4)
        self.assertTrue(hero.is_down and not hero.is_dead)
        self.campaign.refresh_from_db()
        no_interpret = ScriptedGM(interpret_error=AssertionError('no debe interpretarse'))
        self.assertEqual(self.submit('ataco otra vez', gm=no_interpret,
                                     dice=FixedDice([1, 1])).intent, {'action': 'stabilize'})

    def test_estabilizarse_no_consulta_al_interprete_y_recobra_el_sentido(self):
        Hero.objects.filter(campaign=self.campaign).update(hp=-4)
        gm = ScriptedGM(interpret_error=AssertionError('no debe interpretarse'))
        turn = self.submit('cualquier cosa', gm=gm, dice=FixedDice([5, 5]))
        self.assertEqual(turn.status, Turn.Status.COMPLETE)
        self.assertEqual(turn.events[0]['type'], 'stabilized')
        hero = Hero.objects.get()
        self.assertEqual(hero.hp, 1)
        self.assertFalse(hero.is_down)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.revision, 1)

    def test_fallar_al_estabilizarse_acerca_a_la_muerte_y_a_menos_10_muere(self):
        Hero.objects.filter(campaign=self.campaign).update(hp=-8)
        self.submit('x', dice=FixedDice([1, 1]))
        self.assertEqual(Hero.objects.get().hp, -9)
        self.campaign.refresh_from_db()
        turn = self.submit('x', dice=FixedDice([1, 1]))
        self.assertIn('hero_dead', [e['type'] for e in turn.events])
        hero = Hero.objects.get()
        self.assertTrue(hero.is_dead)
        self.campaign.refresh_from_db()
        muerto = self.submit('otra vez')
        self.assertEqual(muerto.status, Turn.Status.REJECTED)
        self.assertIn('ha muerto', muerto.rejection_reason)

    def test_descanso_tras_el_combate_restaura_salud_y_mana(self):
        Hero.objects.filter(campaign=self.campaign).update(hp=3)
        turn = self.submit('descanso junto al fuego')
        self.assertEqual(turn.events[0]['type'], 'rest')
        hero = Hero.objects.get()
        self.assertEqual(hero.hp, hero.max_hp)

    def test_no_se_puede_descansar_con_enemigos_a_la_vista(self):
        Hero.objects.filter(campaign=self.campaign).update(hp=3)
        spawn_foe(self.campaign, 'lobo')
        self.campaign.refresh_from_db()
        turn = self.submit('descanso')
        self.assertEqual(turn.status, Turn.Status.REJECTED)
        self.assertEqual(Hero.objects.get().hp, 3)

    def test_pv_no_bajan_de_menos_10(self):
        Hero.objects.filter(campaign=self.campaign).update(hp=1)
        spawn_foe(self.campaign, 'lobo')
        Foe.objects.update(damage='1d6+30')
        self.campaign.refresh_from_db()
        # héroe falla [1,1]; lobo impacta [1,10]... 2d10=[10,5]+3=18 >= CA 18, daño 1d6=6 +30
        self.submit('ataco', dice=FixedDice(HERO_FIRST + [1, 1, 10, 5, 6]))
        self.assertEqual(Hero.objects.get().hp, -10)

    # ------------------------------------------------------ validación y rechazo
    def test_texto_vacio_o_demasiado_largo(self):
        for texto in ('', '   ', 'x' * 501):
            with self.subTest(texto=len(texto)), self.assertRaises(TurnError):
                self.submit(texto)
        self.assertEqual(Turn.objects.count(), 0)

    def test_revision_obsoleta_se_rechaza_sin_aplicar_nada(self):
        spawn_foe(self.campaign, 'lobo')
        turn = self.submit('ataco', revision=0, dice=FixedDice([10, 10, 3]))
        self.assertEqual(turn.status, Turn.Status.REJECTED)
        self.assertEqual(Foe.objects.get().hp, 13)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.revision, 1)

    def test_objetivo_inexistente_se_rechaza_con_motivo(self):
        gm = ScriptedGM({'action': 'attack', 'target_id': 'dragon_9'})
        turn = self.submit('ataco', gm=gm)
        self.assertEqual(turn.status, Turn.Status.REJECTED)
        self.assertIn('dragon_9', turn.rejection_reason)

    # ----------------------------------------------------------- idempotencia
    def test_reenviar_la_misma_peticion_no_repite_efectos(self):
        spawn_foe(self.campaign, 'lobo')
        rid = uuid.uuid4()
        dice = FixedDice(HERO_FIRST + [1, 1, 1, 1])
        first = self.submit('ataco', request_id=rid, dice=dice, revision=1)
        second = self.submit('ataco', request_id=rid, dice=FixedDice([]), revision=1)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Turn.objects.count(), 1)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.revision, 2)

    def test_reutilizar_el_identificador_con_otro_texto_se_rechaza(self):
        rid = uuid.uuid4()
        self.submit('hola', request_id=rid)
        with self.assertRaises(TurnConflict):
            self.submit('otra cosa', request_id=rid)
        self.assertEqual(Turn.objects.count(), 1)

    def test_el_mismo_identificador_en_otra_partida_es_independiente(self):
        rid = uuid.uuid4()
        self.submit('hola', request_id=rid)
        other = make_game(self.user)
        submit_turn(other, request_id=rid, text='hola', expected_revision=0, gm=FakeGameMaster(),
                    dice=FixedDice([]))
        self.assertEqual(Turn.objects.count(), 2)

    # ------------------------------------------------------ fallos del modelo
    def test_intencion_invalida_se_convierte_en_aclaracion_sin_efectos(self):
        spawn_foe(self.campaign, 'lobo')
        for raw in ({'action': 'attack', 'target_id': 'lobo_1', 'hp': 0}, {'action': 'regalar_oro'}, 'basura', None):
            with self.subTest(raw=raw):
                self.campaign.refresh_from_db()
                turn = self.submit('haz algo', gm=ScriptedGM(raw))
                self.assertEqual(turn.intent, {'action': 'clarify', 'clarification': FALLBACK_CLARIFICATION})
                self.assertEqual(Foe.objects.get().hp, 13)

    def test_si_el_interprete_falla_no_se_corrompe_la_partida(self):
        turn = self.submit('algo', gm=ScriptedGM(interpret_error=TimeoutError('ollama caído')))
        self.assertEqual(turn.intent['action'], 'clarify')
        self.assertEqual(turn.status, Turn.Status.COMPLETE)

    def test_si_el_narrador_falla_el_resultado_queda_confirmado_y_se_reintenta(self):
        spawn_foe(self.campaign, 'lobo')
        gm = ScriptedGM(ATTACK, narrate_error=TimeoutError('ollama caído'))
        turn = self.submit('ataco', gm=gm, dice=FixedDice(HERO_FIRST + [1, 1, 1, 1]), revision=1)
        self.assertEqual(turn.status, Turn.Status.PENDING_NARRATION)
        self.assertEqual(len(turn.events), 3)  # el resultado mecánico está confirmado
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.revision, 2)

        gm.narrate_error = None
        narrate_turn(turn, gm)
        turn.refresh_from_db()
        self.assertEqual(turn.status, Turn.Status.COMPLETE)
        self.assertTrue(turn.narration)
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.revision, 2)  # reintentar narrar no repite efectos

    def test_narrar_dos_veces_no_vuelve_a_llamar_al_modelo(self):
        gm = ScriptedGM({'action': 'converse'})
        turn = self.submit('hola', gm=gm)
        narrate_turn(turn, gm)
        self.assertEqual(gm.narrate_calls, 1)


class SpawnFoeTests(TestCase):
    def setUp(self):
        self.campaign = make_game(User.objects.create_user('a', 'a@example.com', 'x'))

    def test_refs_unicos_y_revision(self):
        a, b = spawn_foe(self.campaign, 'lobo'), spawn_foe(self.campaign, 'lobo')
        self.assertEqual((a.ref, b.ref), ('lobo_1', 'lobo_2'))
        self.assertEqual(self.campaign.revision, 2)
        self.assertEqual((a.hp, a.armor_class, a.attack_bonus, a.damage), (13, 14, 3, '1d6+1'))

    def test_monstruo_desconocido(self):
        with self.assertRaises(ValueError):
            spawn_foe(self.campaign, 'dragon')


class TurnViewTests(TestCase):
    def setUp(self):
        self.a = User.objects.create_user('a', 'a@example.com', 'x')
        self.b = User.objects.create_user('b', 'b@example.com', 'x')
        self.campaign = make_game(self.a)
        self.url = reverse('game:turn_submit', args=[self.campaign.pk])
        self.detail = reverse('game:campaign_detail', args=[self.campaign.pk])
        self.client.force_login(self.a)

    def post(self, **extra):
        data = {'text': 'hola', 'request_id': str(uuid.uuid4()), 'revision': '0'}
        data.update(extra)
        return self.client.post(self.url, data)

    def test_la_pagina_ofrece_formulario_con_identificador_y_revision(self):
        response = self.client.get(self.detail)
        self.assertContains(response, 'name="request_id"')
        self.assertContains(response, 'name="revision" value="0"')

    def test_enviar_una_accion_y_ver_la_narracion(self):
        self.assertRedirects(self.post(text='busco huellas'), self.detail)
        response = self.client.get(self.detail)
        self.assertContains(response, 'busco huellas')
        self.assertContains(response, '2d10')

    def test_solo_post(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_peticion_mal_formada(self):
        for extra in ({'request_id': 'no-es-uuid'}, {'revision': 'abc'}, {'revision': ''}):
            with self.subTest(extra=extra):
                response = self.post(**extra)
                self.assertRedirects(response, self.detail)
        self.assertEqual(Turn.objects.count(), 0)

    def test_texto_vacio_muestra_error(self):
        response = self.client.post(self.url, {'text': ' ', 'request_id': str(uuid.uuid4()), 'revision': '0'},
                                    follow=True)
        self.assertContains(response, 'Escribe qué quieres hacer')

    def test_un_caracter_nulo_se_rechaza_sin_error(self):
        """B6: PostgreSQL no guarda el carácter nulo; antes de guardar nada, se rechaza."""
        response = self.client.post(self.url, {'text': 'hola\x00', 'request_id': str(uuid.uuid4()),
                                               'revision': '0'}, follow=True)
        self.assertContains(response, 'La acción tiene caracteres no válidos.')
        self.assertEqual(Turn.objects.count(), 0)

    def test_rechazo_se_muestra_al_jugador(self):
        Hero.objects.filter(campaign=self.campaign).update(hp=-10)
        response = self.client.post(self.url, {'text': 'hola', 'request_id': str(uuid.uuid4()), 'revision': '0'},
                                    follow=True)
        self.assertContains(response, 'ha muerto')

    def test_no_se_puede_actuar_en_la_partida_de_otro(self):
        self.client.force_login(self.b)
        self.assertEqual(self.post().status_code, 404)
        self.assertEqual(Turn.objects.count(), 0)

    def test_anonimo_va_al_login(self):
        self.client.logout()
        response = self.post()
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('account_login'), response.url)

    def test_otro_usuario_no_ve_los_turnos_ajenos(self):
        self.post(text='secreto de A')
        other = make_game(self.b)
        self.client.force_login(self.b)
        response = self.client.get(reverse('game:campaign_detail', args=[other.pk]))
        self.assertNotContains(response, 'secreto de A')

    def test_el_heroe_caido_solo_ve_el_boton_de_estabilizarse(self):
        Hero.objects.filter(campaign=self.campaign).update(hp=-2)
        response = self.client.get(self.detail)
        self.assertContains(response, 'Intentar estabilizarse')
        self.assertNotContains(response, '<textarea')

    def test_estabilizarse_desde_la_vista(self):
        Hero.objects.filter(campaign=self.campaign).update(hp=-2)
        self.post(text='Intento mantenerme con vida')
        turn = Turn.objects.get()
        self.assertEqual(turn.intent, {'action': 'stabilize'})

    def test_el_heroe_sano_ve_el_cuadro_de_texto(self):
        self.assertContains(self.client.get(self.detail), '<textarea')

    def test_el_heroe_muerto_se_indica(self):
        Hero.objects.filter(campaign=self.campaign).update(hp=-10)
        self.assertContains(self.client.get(self.detail), 'ha muerto')


class InvocationTraceTests(TestCase):
    def setUp(self):
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.campaign = make_game(User.objects.create_user('a', 'a@example.com', 'x'))

    def run_turn(self, gm):
        return submit_turn(self.campaign, request_id=uuid.uuid4(), text='hola', expected_revision=0,
                           gm=gm, dice=FixedDice([]))

    def test_se_registra_cada_llamada_al_modelo(self):
        from narrator.base import InterpretContext, NarrationContext  # noqa: F401
        from narrator.ollama import CallInfo

        class Traced(FakeGameMaster):
            last_call = None

            def interpret(self, context, text):
                self.last_call = CallInfo('interpret', 'm1', 'v9', 120, True)
                return {'action': 'converse'}

            def narrate(self, context):
                self.last_call = CallInfo('narrate', 'm1', 'v9', 340, True)
                return 'Texto.'

        turn = self.run_turn(Traced())
        calls = list(AIInvocation.objects.values_list('kind', 'model', 'prompt_version', 'duration_ms', 'ok'))
        self.assertEqual(calls, [('interpret', 'm1', 'v9', 120, True), ('narrate', 'm1', 'v9', 340, True)])
        self.assertEqual(AIInvocation.objects.filter(turn=turn).count(), 2)

    def test_tambien_se_registran_los_fallos(self):
        from narrator.ollama import CallInfo

        class Failing(FakeGameMaster):
            last_call = None

            def interpret(self, context, text):
                self.last_call = CallInfo('interpret', 'm1', 'v9', 5000, False, 'timeout')
                raise TimeoutError('timeout')

        turn = self.run_turn(Failing())
        self.assertEqual(turn.intent['action'], 'clarify')
        self.assertEqual(AIInvocation.objects.get(kind='interpret').error, 'timeout')

    def test_el_maestro_falso_no_genera_trazas(self):
        self.run_turn(FakeGameMaster())
        self.assertEqual(AIInvocation.objects.count(), 0)


class ClarifyNarrationTests(TestCase):
    def test_la_aclaracion_se_muestra_tal_cual_sin_llamar_al_narrador(self):
        campaign = make_game(User.objects.create_user('a', 'a@example.com', 'x'))
        gm = ScriptedGM({'action': 'clarify', 'clarification': '¿A quién atacas?'})
        turn = submit_turn(campaign, request_id=uuid.uuid4(), text='ataco', expected_revision=0,
                           gm=gm, dice=FixedDice([]))
        self.assertEqual((turn.status, turn.narration), (Turn.Status.COMPLETE, '¿A quién atacas?'))
        self.assertEqual(gm.narrate_calls, 0)
