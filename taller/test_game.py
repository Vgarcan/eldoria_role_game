"""Taller → Juego: cómo está el servicio, las llamadas al modelo, las partidas en juego y las narraciones
sin contar. Solo mira; nunca enseña la dirección de Ollama ni datos de los jugadores."""
import uuid
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from game.models import AIInvocation, Hero, Turn
from game.services import GM_UNAVAILABLE, INTERNAL_ERROR
from game.test_turns import make_game
from narrator.ollama import OllamaGameMaster, ServiceCheck
from world.models import Place

from .tests import author

User = get_user_model()
URL = reverse('taller:game_status')
ALL = ('view_campaign', 'view_turn', 'view_aiinvocation')


def watcher(username='vigia', perms=ALL):
    """Una cuenta normal con permisos para ver el juego (y nada del mundo)."""
    user = User.objects.create_user(username, f'{username}@example.com', 'x')
    group = Group.objects.create(name=f'Juego {username}')
    group.permissions.set(Permission.objects.filter(content_type__app_label='game', codename__in=perms))
    user.groups.add(group)
    return user


def turn(campaign, ago=timedelta(0), **fields):
    created = Turn.objects.create(campaign=campaign, request_id=uuid.uuid4(), player_text='hola', revision_seen=0,
                                  **fields)
    Turn.objects.filter(pk=created.pk).update(created_at=timezone.now() - ago)
    return created


OLLAMA = override_settings(GAME_MASTER='narrator.ollama.OllamaGameMaster', OLLAMA_BASE_URL='http://ollama.example:11434',
                           OLLAMA_MODEL='qwen3.5:9b')


class GameAccessTests(TestCase):
    def test_sin_sesion_lleva_al_login(self):
        response = self.client.get(URL)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('account_login'), response['Location'])

    def test_un_jugador_no_lo_ve(self):
        self.client.force_login(User.objects.create_user('jugador', 'j@example.com', 'x'))
        self.assertEqual(self.client.get(URL).status_code, 404)

    def test_quien_solo_edita_el_mundo_no_lo_ve(self):
        self.client.force_login(author())
        self.assertEqual(self.client.get(URL).status_code, 404)
        self.assertNotContains(self.client.get(reverse('taller:home')), URL)

    def test_con_ver_partidas_entra_sin_ser_del_equipo(self):
        user = watcher(perms=('view_campaign',))
        self.assertFalse(user.is_staff)
        self.client.force_login(user)
        response = self.client.get(URL)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{URL}" aria-current="page"')
        # Sin ver turnos ni llamadas, esas partes no salen.
        self.assertNotContains(response, 'Llamadas al modelo')
        self.assertNotContains(response, 'Narraciones sin contar')
        # El inicio también se abre, sin nada del mundo que no puede ver.
        home = self.client.get(reverse('taller:home'))
        self.assertEqual(home.status_code, 200)
        self.assertNotContains(home, reverse('taller:place_list'))

    def test_el_superusuario_lo_ve_todo(self):
        self.client.force_login(User.objects.create_superuser('admin', 'admin@example.com', 'x'))
        response = self.client.get(URL)
        self.assertContains(response, 'Llamadas al modelo')
        self.assertContains(response, 'Narraciones sin contar')


class GameStatusTests(TestCase):
    def setUp(self):
        self.client.force_login(watcher())
        self.player = User.objects.create_user('jugadora', 'jugadora@example.com', 'x')

    def page(self, check=None):
        if check is None:
            return self.client.get(URL)
        with OLLAMA, mock.patch.object(OllamaGameMaster, 'check', return_value=check) as checked:
            response = self.client.get(URL)
        checked.assert_called_once_with(timeout=3)
        return response

    # ------------------------------------------------------------ servicio
    def test_con_el_falso_no_hay_nada_que_comprobar(self):
        self.assertContains(self.page(), 'Usas el Maestro de Juego falso')

    def test_responde_con_el_modelo_cargado(self):
        response = self.page(ServiceCheck(True, 42, True, True))
        self.assertContains(response, 'Responde y tiene el modelo cargado.')
        self.assertContains(response, 'qwen3.5:9b')
        self.assertContains(response, '42 ms')
        self.assertNotContains(response, 'ollama.example')  # nunca la dirección

    def test_sin_cargar_avisa_de_que_la_primera_tarda(self):
        self.assertContains(self.page(ServiceCheck(True, 40, True, False)), 'la primera acción tardará más')

    def test_no_responde(self):
        response = self.page(ServiceCheck(False, problem='unreachable'))
        self.assertContains(response, 'No responde: está apagado, la red falla o tarda más de 3 s.')
        self.assertContains(response, 'taller-status--error')
        self.assertNotContains(response, 'ollama.example')

    def test_sin_el_modelo_dice_como_instalarlo(self):
        response = self.page(ServiceCheck(True, 40, False, False, 'model_missing'))
        self.assertContains(response, 'instálalo con «ollama pull qwen3.5:9b»')

    def test_error_http(self):
        self.assertContains(self.page(ServiceCheck(True, 40, problem='http', http_status=401)),
                            'Responde con un error HTTP 401.')

    def test_rechazos_por_el_servicio_en_los_dos_idiomas(self):
        campaign = make_game(self.player)
        with translation.override('en'):
            english = str(GM_UNAVAILABLE)
        turn(campaign, status=Turn.Status.REJECTED, rejection_reason=str(GM_UNAVAILABLE))
        turn(campaign, status=Turn.Status.REJECTED, rejection_reason=english)
        turn(campaign, status=Turn.Status.REJECTED, rejection_reason=str(INTERNAL_ERROR))
        turn(campaign, status=Turn.Status.REJECTED, rejection_reason='Ya está descansado.')  # del jugador: no cuenta
        turn(campaign, ago=timedelta(days=2), status=Turn.Status.REJECTED, rejection_reason=str(GM_UNAVAILABLE))
        response = self.page()
        self.assertEqual(response.context['rejections'], {'unavailable': 2, 'busy': 0, 'internal': 1})

    # ------------------------------------------------------------ llamadas
    def test_llamadas_de_las_ultimas_24_horas(self):
        campaign = make_game(self.player)
        for kind, ms, ok in (('interpret', 700, True), ('interpret', 900, True), ('narrate', 2000, False)):
            AIInvocation.objects.create(campaign=campaign, kind=kind, model='qwen3.5:9b', prompt_version='v8',
                                        duration_ms=ms, ok=ok, error='' if ok else 'plazo total agotado')
        old = AIInvocation.objects.create(campaign=campaign, kind='narrate', model='qwen3.5:9b', prompt_version='v7',
                                          duration_ms=1, ok=True)
        AIInvocation.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=2))
        calls = self.page().context['calls']
        self.assertEqual([(r['label'], r['n'], r['failed'], r['top']) for r in calls['rows']],
                         [('Interpretar', 2, 0, 900), ('Narrar', 1, 1, 2000)])
        self.assertEqual([(v['prompt_version'], v['n']) for v in calls['versions']], [('v8', 3)])
        self.assertEqual([error for _, _, error in calls['errors']], ['plazo total agotado'])

    def test_los_errores_no_ensenan_direcciones(self):
        campaign = make_game(self.player)
        AIInvocation.objects.create(campaign=campaign, kind='narrate', model='m', prompt_version='v8', duration_ms=1,
                                    ok=False, error='Ollama no disponible: <urlopen error http://10.0.0.5:11434/x>')
        AIInvocation.objects.create(campaign=campaign, kind='narrate', model='m', prompt_version='v8', duration_ms=1,
                                    ok=False, error='sin respuesta de 192.168.1.20:11434')
        response = self.page()
        self.assertNotContains(response, '10.0.0.5')
        self.assertNotContains(response, '192.168.1.20')
        self.assertContains(response, 'Ollama no disponible: &lt;urlopen error …')

    # ------------------------------------------------------------ partidas
    def test_partidas_en_juego(self):
        village = Place.objects.create(slug='villa', kind=Place.Kind.SETTLEMENT, name='Villa del Roble')
        playing = make_game(self.player, name='Aria')
        playing.place = village
        playing.title = 'La partida de hoy'
        playing.save()
        turn(playing)
        turn(playing, ago=timedelta(hours=2))
        quiet = make_game(self.player)
        quiet.title = 'La de anteayer'
        quiet.save()
        turn(quiet, ago=timedelta(days=2))
        response = self.page()
        self.assertContains(response, 'La partida de hoy')
        self.assertContains(response, 'Aria · Villa del Roble · 2 acciones')
        self.assertNotContains(response, 'La de anteayer')
        self.assertContains(response, '1 partida con alguna acción en las últimas 24 horas, de 2 en total.')
        self.assertNotContains(response, 'jugadora')  # ni el nombre ni el correo del jugador

    def test_avisa_de_datos_no_validos_y_de_partidas_sin_lugar(self):
        campaign = make_game(self.player)
        turn(campaign)
        Hero.objects.filter(campaign=campaign).update(xp=10)  # ya le tocaría el nivel 2: el motor no lo acepta
        response = self.page()
        self.assertContains(response, 'Datos no válidos')
        self.assertContains(response, 'Sin lugar')

    # ------------------------------------------------------------ narraciones
    def test_narraciones_sin_contar(self):
        campaign = make_game(self.player)
        campaign.title = 'Atascada'
        campaign.save()
        turn(campaign, status=Turn.Status.PENDING_NARRATION, narration_attempts=2)
        turn(campaign, status=Turn.Status.PENDING_NARRATION)
        turn(campaign, status=Turn.Status.COMPLETE)
        response = self.page()
        self.assertEqual(response.context['pending']['states'], {'failed': 1, 'running': 0, 'queued': 1})
        self.assertContains(response, 'Falló')
        self.assertContains(response, '2 intentos')
        self.assertContains(response, 'Tras 5 intentos fallidos se cuentan solo los hechos.')

    def test_sin_narraciones_pendientes(self):
        self.assertContains(self.page(), 'Ninguna: todas las acciones resueltas ya están contadas.')
