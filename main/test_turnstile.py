"""La entrada con Cloudflare Turnstile (main/turnstile.py, TurnstileGateMiddleware y /paso/).

Nunca se llama a Cloudflare: `urlopen` se simula. Las claves son las de prueba de Cloudflare o
inventadas.
"""
import json
import re
import time
from unittest import mock
from urllib.error import URLError
from urllib.parse import parse_qs

from django.contrib.staticfiles import finders
from django.core.cache import cache
from django.core.checks import run_checks
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from . import turnstile
from .views import _same_site_path

KEYS = override_settings(TURNSTILE_SITE_KEY='1x00000000000000000000BB',
                         TURNSTILE_SECRET_KEY='1x0000000000000000000000000000000AA')
NAVIGATE = {'HTTP_SEC_FETCH_MODE': 'navigate', 'HTTP_ACCEPT': 'text/html,application/xhtml+xml'}
PASS = reverse('main:turnstile_pass')


def cloudflare(body):
    """Simula la respuesta de siteverify. Devuelve el mock para ver qué se le mandó."""
    response = mock.MagicMock()
    response.read.return_value = body if isinstance(body, bytes) else json.dumps(body).encode()
    response.__enter__.return_value = response
    return mock.patch('main.turnstile.urlopen', return_value=response)


def sent_fields(urlopen):
    request = urlopen.call_args.args[0]
    return {k: v[0] for k, v in parse_qs(request.data.decode()).items()}


class WithoutKeysTests(TestCase):
    def test_sin_claves_no_hay_entrada(self):
        self.assertFalse(turnstile.enabled())
        self.assertEqual(self.client.get('/', **NAVIGATE).status_code, 200)

    def test_sin_claves_paso_no_hace_nada(self):
        response = self.client.post(PASS, {'token': 'x'})
        self.assertEqual(response.json(), {'ok': True})
        self.assertNotIn(turnstile.PASS_COOKIE, response.cookies)


@KEYS
class GateTests(TestCase):
    def test_quien_navega_sin_paso_ve_la_pantalla_de_carga(self):
        response = self.client.get('/', **NAVIGATE)
        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, 'main/gate.html')
        self.assertContains(response, 'data-site-key="1x00000000000000000000BB"', status_code=403)
        self.assertContains(response, f'data-action="{turnstile.ACTION}"', status_code=403)
        self.assertContains(response, 'Cargando', status_code=403)
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(response['X-Robots-Tag'], 'noindex')
        self.assertIn('csrftoken', response.cookies)  # para mandar el resultado a /paso/

    def test_nunca_lleva_la_clave_secreta(self):
        response = self.client.get('/', **NAVIGATE)
        self.assertNotIn('1x0000000000000000000000000000000AA', response.content.decode())

    def test_en_ingles(self):
        response = self.client.get('/', HTTP_ACCEPT_LANGUAGE='en', **NAVIGATE)
        self.assertContains(response, 'Loading', status_code=403)
        self.assertContains(response, 'data-language="en"', status_code=403)

    def test_navegador_sin_sec_fetch_que_pide_html(self):
        response = self.client.get('/partidas/', HTTP_ACCEPT='text/html')
        self.assertTemplateUsed(response, 'main/gate.html')

    def test_sin_navegador_un_403_corto(self):
        for headers in ({}, {'HTTP_ACCEPT': '*/*'}, {'HTTP_SEC_FETCH_MODE': 'cors'},
                        {'HTTP_ACCEPT': 'text/html', 'HTTP_X_REQUESTED_WITH': 'fetch'}):
            with self.subTest(headers=headers):
                response = self.client.get('/', **headers)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response['Content-Type'], 'text/plain; charset=utf-8')
                self.assertEqual(response.content.decode(), 'Vuelve a cargar la página para seguir.')

    def test_la_salud_y_la_verificacion_no_pasan_por_la_entrada(self):
        self.assertEqual(self.client.get(reverse('main:health')).status_code, 200)
        self.assertTrue(turnstile.is_exempt(PASS))
        self.assertTrue(turnstile.is_exempt('/static/css/pages/gate.css'))
        self.assertFalse(turnstile.is_exempt('/staticos/'))
        self.assertFalse(turnstile.is_exempt('/admin/'))

    def test_vuelve_a_la_misma_pagina(self):
        response = self.client.get('/licencia/?a=1&b=2', **NAVIGATE)
        self.assertContains(response, 'data-next="/licencia/?a=1&amp;b=2"', status_code=403)

    def test_un_formulario_enviado_vuelve_a_la_pagina_de_antes(self):
        response = self.client.post('/idioma/', {'language': 'en'}, HTTP_REFERER='http://testserver/partidas/3/',
                                    **NAVIGATE)
        self.assertContains(response, 'data-next="/partidas/3/"', status_code=403)
        response = self.client.post('/idioma/', HTTP_REFERER='https://otra.example/trampa/', **NAVIGATE)
        self.assertContains(response, 'data-next="/"', status_code=403)

    def test_nunca_lleva_a_otra_web(self):
        request = RequestFactory().get('/')
        self.assertIsNone(_same_site_path('//otra.example/x', request))
        self.assertIsNone(_same_site_path('https://otra.example/x', request))
        self.assertIsNone(_same_site_path('/\\otra.example', request))
        self.assertEqual(_same_site_path('/partidas/?x=1', request), '/partidas/?x=1')

    def test_los_estaticos_de_la_pantalla_existen(self):
        html = self.client.get('/', **NAVIGATE).content.decode()
        paths = re.findall(r'/static/([^"]+)"', html)
        self.assertTrue(paths)
        for path in paths:
            self.assertIsNotNone(finders.find(path), f'No existe el estático: {path}')


@KEYS
class PassCookieTests(TestCase):
    def give(self, client, at=None):
        """Pone en el cliente un paso firmado como si se hubiera dado en `at`."""
        response = HttpResponse()
        with mock.patch('django.core.signing.time.time', return_value=at or time.time()):
            turnstile.give_pass(response)
        client.cookies[turnstile.PASS_COOKIE] = response.cookies[turnstile.PASS_COOKIE].value

    def test_con_paso_se_entra(self):
        self.give(self.client)
        self.assertTemplateUsed(self.client.get('/', **NAVIGATE), 'main/landing.html')

    def test_el_paso_caduca(self):
        self.give(self.client, at=time.time() - 25 * 3600)
        self.assertEqual(self.client.get('/', **NAVIGATE).status_code, 403)

    @override_settings(TURNSTILE_PASS_HOURS=48)
    def test_cuanto_dura_se_configura(self):
        self.give(self.client, at=time.time() - 25 * 3600)
        self.assertEqual(self.client.get('/', **NAVIGATE).status_code, 200)

    def test_un_paso_falso_no_vale(self):
        self.client.cookies[turnstile.PASS_COOKIE] = '1:falso:firma'
        self.assertEqual(self.client.get('/', **NAVIGATE).status_code, 403)

    def test_el_paso_de_otra_cookie_firmada_no_vale(self):
        response = HttpResponse()
        response.set_signed_cookie('otra', '1', salt=turnstile.PASS_SALT)
        self.client.cookies[turnstile.PASS_COOKIE] = response.cookies['otra'].value
        self.assertEqual(self.client.get('/', **NAVIGATE).status_code, 403)


@KEYS
class VerifyTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_cloudflare_lo_confirma_y_se_da_el_paso(self):
        with cloudflare({'success': True, 'action': turnstile.ACTION, 'hostname': 'eldoria.example.com'}) as urlopen:
            response = self.client.post(PASS, {'token': 'XXXX.DUMMY.TOKEN.XXXX'})
        self.assertEqual(response.json(), {'ok': True})
        cookie = response.cookies[turnstile.PASS_COOKIE]
        self.assertTrue(cookie['httponly'])
        self.assertEqual(cookie['samesite'], 'Lax')
        self.assertEqual(cookie['max-age'], 24 * 3600)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, turnstile.SITEVERIFY_URL)
        self.assertEqual(urlopen.call_args.kwargs['timeout'], turnstile.VERIFY_TIMEOUT)
        self.assertEqual(sent_fields(urlopen), {'secret': '1x0000000000000000000000000000000AA',
                                                'response': 'XXXX.DUMMY.TOKEN.XXXX'})
        # Con el paso, la web se abre.
        self.assertTemplateUsed(self.client.get('/', **NAVIGATE), 'main/landing.html')

    def test_las_claves_de_prueba_no_devuelven_la_accion(self):
        with cloudflare({'success': True, 'hostname': 'example.com'}):
            self.assertEqual(self.client.post(PASS, {'token': 'XXXX.DUMMY.TOKEN.XXXX'}).status_code, 200)

    def test_la_ip_solo_si_es_la_del_visitante(self):
        with cloudflare({'success': True}) as urlopen:
            self.client.post(PASS, {'token': 't'}, REMOTE_ADDR='8.8.8.8')
        self.assertEqual(sent_fields(urlopen)['remoteip'], '8.8.8.8')
        with cloudflare({'success': True}) as urlopen:
            self.client.post(PASS, {'token': 't'}, REMOTE_ADDR='127.0.0.1')  # un proxy local
        self.assertNotIn('remoteip', sent_fields(urlopen))

    def test_token_rechazado(self):
        for body in ({'success': False, 'error-codes': ['invalid-input-response']},
                     {'success': False, 'error-codes': ['timeout-or-duplicate']},
                     {'success': True, 'action': 'otra'}):
            with self.subTest(body=body), cloudflare(body):
                response = self.client.post(PASS, {'token': 't'})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {'ok': False, 'problem': 'rejected'})
                self.assertNotIn(turnstile.PASS_COOKIE, response.cookies)

    def test_clave_secreta_mal_puesta(self):
        with cloudflare({'success': False, 'error-codes': ['invalid-input-secret']}), \
                self.assertLogs('main.turnstile', 'ERROR') as logs:
            response = self.client.post(PASS, {'token': 't'})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['problem'], 'unavailable')
        self.assertIn('invalid-input-secret', logs.output[0])
        self.assertNotIn('1x0000000000000000000000000000000AA', ''.join(logs.output))

    def test_cloudflare_no_responde_o_responde_mal(self):
        failures = [mock.patch('main.turnstile.urlopen', side_effect=URLError('sin red')),
                    mock.patch('main.turnstile.urlopen', side_effect=TimeoutError()),
                    cloudflare(b'<html>no es json</html>'), cloudflare(b'[1, 2]'),
                    cloudflare(b'{' + b' ' * turnstile.MAX_RESPONSE_BYTES + b'}')]
        for failure in failures:
            with self.subTest(failure=failure), failure, self.assertLogs('main.turnstile', 'WARNING'):
                response = self.client.post(PASS, {'token': 't'})
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json(), {'ok': False, 'problem': 'unavailable'})

    def test_token_vacio_o_enorme_sin_llamar_a_cloudflare(self):
        with mock.patch('main.turnstile.urlopen') as urlopen:
            for token in ('', 'x' * (turnstile.MAX_TOKEN_LEN + 1)):
                response = self.client.post(PASS, {'token': token})
                self.assertEqual(response.json(), {'ok': False, 'problem': 'bad_token'})
        urlopen.assert_not_called()

    @override_settings(TURNSTILE_VERIFY_PER_MINUTE=2)
    def test_limite_por_ip(self):
        with cloudflare({'success': False, 'error-codes': ['invalid-input-response']}) as urlopen:
            for _ in range(2):
                self.client.post(PASS, {'token': 't'}, REMOTE_ADDR='8.8.8.8')
            response = self.client.post(PASS, {'token': 't'}, REMOTE_ADDR='8.8.8.8')
            self.assertEqual(response.status_code, 429)
            self.assertEqual(response.json(), {'ok': False, 'problem': 'busy'})
            # Otra IP no lo nota.
            self.assertEqual(self.client.post(PASS, {'token': 't'}, REMOTE_ADDR='8.8.4.4').status_code, 400)
        self.assertEqual(urlopen.call_count, 3)

    def test_solo_por_post_y_con_csrf(self):
        self.assertEqual(self.client.get(PASS).status_code, 405)
        client = self.client_class(enforce_csrf_checks=True)
        with mock.patch('main.turnstile.urlopen') as urlopen:
            self.assertEqual(client.post(PASS, {'token': 't'}).status_code, 403)
        urlopen.assert_not_called()


class DeployChecksTests(SimpleTestCase):
    def ids(self):
        return {m.id for m in run_checks(include_deployment_checks=True) if (m.id or '').startswith('main.W00')}

    def test_sin_turnstile_avisa(self):
        self.assertIn('main.W005', self.ids())

    @KEYS
    def test_con_claves_de_prueba_avisa(self):
        self.assertIn('main.W006', self.ids())
        self.assertNotIn('main.W005', self.ids())

    @override_settings(TURNSTILE_SITE_KEY='0x4AAAAAAA-clave-de-ejemplo',
                       TURNSTILE_SECRET_KEY='0x4AAAAAAA-secreta-de-ejemplo')
    def test_con_claves_de_verdad_no_avisa(self):
        self.assertFalse({'main.W005', 'main.W006'} & self.ids())
