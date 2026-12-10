"""H4: concurrencia real, con PostgreSQL.

En SQLite toda la base de datos se bloquea a la vez y `select_for_update` no hace nada, así que
estas pruebas solo corren con PostgreSQL: en local con TEST_DATABASE_URL (guía operativa,
sección 9) y siempre en la CI. Cada una lanza varias peticiones a la vez en hilos con su propia
conexión y comprueba que el resultado es el de haberlas hecho de una en una.
"""
import threading
import time
import unittest
import uuid
from unittest import mock

from django.db import connection, connections
from django.test import TransactionTestCase, override_settings

from engine.actions import validate_intent
from engine.dice import FixedDice
from game import forms, services
from game.forms import SkillPointsForm
from game.limits import model_slot
from game.models import Campaign, Foe, Hero, Turn
from game.services import _resolve, narrate_turn, spawn_foe, submit_turn
from game.test_turns import HERO_FIRST, User, make_game
from narrator.fake import FakeGameMaster

KILL = HERO_FIRST + [9, 10]  # iniciativa (el héroe primero) y crítico que acaba con un lobo de 1 PV


def run_concurrently(*calls, timeout=30):
    """Ejecuta las llamadas a la vez (cada una en su hilo y con su conexión) y devuelve sus resultados."""
    barrier = threading.Barrier(len(calls))
    results, errors = [None] * len(calls), []

    def worker(index, call):
        try:
            barrier.wait(timeout)
            results[index] = call()
        except BaseException as error:  # noqa: BLE001 - se relanza en el hilo principal
            errors.append(error)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker, args=(i, call)) for i, call in enumerate(calls)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout)
    if any(thread.is_alive() for thread in threads):
        raise AssertionError('Algún hilo no terminó: posible bloqueo mutuo')
    if errors:
        raise errors[0]
    return results


def slowly(function, seconds=0.3):
    """La misma función, pero tarda: así la otra petición llega mientras esta tiene el bloqueo."""
    def wrapper(*args, **kwargs):
        time.sleep(seconds)
        return function(*args, **kwargs)
    return wrapper


@unittest.skipUnless(connection.vendor == 'postgresql', 'solo con PostgreSQL (TEST_DATABASE_URL)')
class PostgresConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create_user('a', 'a@example.com', 'x')
        self.campaign = make_game(self.user)

    def wolf_with_1_hp(self):
        spawn_foe(self.campaign, 'lobo')
        Foe.objects.filter(campaign=self.campaign).update(hp=1)
        self.campaign.refresh_from_db()

    def received_turn(self):
        return Turn.objects.create(campaign=self.campaign, request_id=uuid.uuid4(), player_text='ataco',
                                   revision_seen=self.campaign.revision)

    def attack(self, turn):
        return lambda: _resolve(turn, validate_intent({'action': 'attack', 'target_id': 'lobo_1'}), FixedDice(KILL))

    def test_dos_turnos_a_la_vez_en_la_misma_partida_solo_aplica_uno(self):
        self.wolf_with_1_hp()
        before = self.campaign.revision
        first, second = self.received_turn(), self.received_turn()
        with mock.patch.object(services, 'resolve_intent', slowly(services.resolve_intent)):
            results = run_concurrently(self.attack(first), self.attack(second))
        self.assertEqual(sorted(t.status for t in results), [Turn.Status.PENDING_NARRATION, Turn.Status.REJECTED])
        self.assertEqual(Hero.objects.get().xp, 3)  # una sola recompensa
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.revision, before + 1)

    def test_el_mismo_turno_resuelto_dos_veces_aplica_una(self):
        self.wolf_with_1_hp()
        turn = self.received_turn()
        with mock.patch.object(services, 'resolve_intent', slowly(services.resolve_intent)):
            run_concurrently(self.attack(turn), self.attack(turn))
        self.assertEqual(Hero.objects.get().xp, 3)
        self.assertEqual(Turn.objects.get().status, Turn.Status.PENDING_NARRATION)

    def test_la_misma_peticion_dos_veces_crea_un_solo_turno(self):
        request_id = uuid.uuid4()

        def send():
            campaign = Campaign.objects.get(pk=self.campaign.pk)
            return submit_turn(campaign, request_id=request_id, text='hola', expected_revision=0,
                               gm=FakeGameMaster()).pk

        first, second = run_concurrently(send, send)
        self.assertEqual(first, second)
        self.assertEqual(Turn.objects.count(), 1)

    def test_repartir_puntos_desde_dos_pestanas_no_gasta_de_mas(self):
        Hero.objects.update(skill_points=4)

        def spend():
            form = SkillPointsForm({'buscar': 3}, hero=Hero.objects.get())
            self.assertTrue(form.is_valid(), form.errors)
            return form.save()

        with mock.patch.object(forms, 'spend_skill_points', slowly(forms.spend_skill_points)):
            results = run_concurrently(spend, spend)
        self.assertEqual(sum(r is None for r in results), 1)  # la segunda ve que ya no quedan puntos
        hero = Hero.objects.get()
        self.assertEqual((hero.skill_points, hero.skills.get('buscar')), (1, 3))

    @override_settings(OLLAMA_MAX_CONCURRENT=2, OLLAMA_QUEUE_WAIT=10)
    def test_nunca_hay_mas_llamadas_al_modelo_que_plazas(self):
        gm = type('ModelGM', (), {'calls_model': True})()
        lock, active, peak = threading.Lock(), [0], [0]

        def call_model():
            with model_slot(gm):
                with lock:
                    active[0] += 1
                    peak[0] = max(peak[0], active[0])
                time.sleep(0.3)
                with lock:
                    active[0] -= 1
            return True

        self.assertEqual(run_concurrently(*[call_model] * 5), [True] * 5)  # todas acaban, esperando su turno
        self.assertEqual(peak[0], 2)

    @override_settings(OLLAMA_MAX_CONCURRENT=3, OLLAMA_QUEUE_WAIT=10, OLLAMA_MAX_PER_PLAYER=1)
    def test_un_jugador_nunca_ocupa_mas_plazas_que_las_suyas(self):
        """B7: aunque haya plazas libres, las llamadas de un mismo jugador van de una en una."""
        gm = type('ModelGM', (), {'calls_model': True})()
        lock, active, peak = threading.Lock(), [0], [0]

        def call_model():
            with model_slot(gm, self.user.pk):
                with lock:
                    active[0] += 1
                    peak[0] = max(peak[0], active[0])
                time.sleep(0.3)
                with lock:
                    active[0] -= 1
            return True

        self.assertEqual(run_concurrently(*[call_model] * 4), [True] * 4)
        self.assertEqual(peak[0], 1)

    def test_dos_pestanas_piden_la_misma_narracion_y_el_modelo_narra_una_vez(self):
        turn = submit_turn(self.campaign, request_id=uuid.uuid4(), text='hola', expected_revision=0,
                           gm=FakeGameMaster(), narrate=False)
        calls = []

        class SlowGM(FakeGameMaster):
            def narrate(self, context):
                calls.append(1)
                time.sleep(0.3)
                return super().narrate(context)

        run_concurrently(lambda: narrate_turn(Turn.objects.get(pk=turn.pk), SlowGM()),
                         lambda: narrate_turn(Turn.objects.get(pk=turn.pk), SlowGM()))
        self.assertEqual(len(calls), 1)
        self.assertEqual(Turn.objects.get(pk=turn.pk).status, Turn.Status.COMPLETE)

    def test_enemigos_que_aparecen_a_la_vez_tienen_numeros_distintos(self):
        before = self.campaign.revision

        def spawn():
            return spawn_foe(Campaign.objects.get(pk=self.campaign.pk), 'lobo').ref

        refs = run_concurrently(spawn, spawn, spawn)
        self.assertEqual(sorted(refs), ['lobo_1', 'lobo_2', 'lobo_3'])
        self.campaign.refresh_from_db()
        self.assertEqual(self.campaign.revision, before + 3)
