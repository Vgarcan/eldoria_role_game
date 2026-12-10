"""Etapa 7, producción: settings por entorno, settings de pruebas, límite de tamaño de petición,
comprobación de salud y comprobaciones de despliegue."""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.checks import run_checks
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from _core.env import database_from_url, env_int

PRODUCTION_ENV = {
    'DJANGO_SECRET_KEY': 'clave-de-prueba-larga-y-aleatoria-0123456789-abcdefghijklmnopqrstuvwxyz',
    'DJANGO_DEBUG': 'False',
    'DJANGO_ALLOWED_HOSTS': 'eldoria.example.com',
    'DJANGO_HTTPS': 'True',
    'DJANGO_BEHIND_PROXY': 'True',
    'DJANGO_CSRF_TRUSTED_ORIGINS': 'https://eldoria.example.com',
    'DJANGO_CACHE': 'db',
    'DJANGO_EMAIL_HOST': 'smtp.example.com',
    'DJANGO_EMAIL_PORT': '465',
    'DJANGO_EMAIL_USE_TLS': 'False',
    'DJANGO_EMAIL_USE_SSL': 'True',
    'DATABASE_URL': 'postgres://eldoria:cl%40ve@db.example.com:5433/eldoria?sslmode=require',
    'TURNSTILE_SITE_KEY': '0x4AAAAAAA-clave-de-ejemplo',
    'TURNSTILE_SECRET_KEY': '0x4AAAAAAA-secreta-de-ejemplo',
    'TURNSTILE_PASS_HOURS': '12',
}


def settings_with(env: dict) -> dict:
    """Valores de _core.settings cargados en otro proceso con estas variables de entorno."""
    code = (
        'import json; from _core import settings as s; '
        'print(json.dumps({"secure_cookies": [s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE], '
        '"ssl_redirect": s.SECURE_SSL_REDIRECT, "hsts": s.SECURE_HSTS_SECONDS, '
        '"proxy_header": s.__dict__.get("SECURE_PROXY_SSL_HEADER"), "trusted": s.CSRF_TRUSTED_ORIGINS, '
        '"cache": s.CACHES["default"]["BACKEND"], "mailer": s.MAILERS["default"], '
        '"turnstile": [s.TURNSTILE_SITE_KEY, bool(s.TURNSTILE_SECRET_KEY), s.TURNSTILE_PASS_HOURS], '
        '"db": {k: v for k, v in s.DATABASES["default"].items() if k != "NAME" or isinstance(v, str)}}))'
    )
    result = subprocess.run([sys.executable, '-c', code], cwd=settings.BASE_DIR, capture_output=True, text=True,
                            env={**os.environ, **env}, timeout=60, check=True)
    return json.loads(result.stdout)


class TestSettingsTests(SimpleTestCase):
    """S14: las pruebas tienen su propio módulo de settings y nunca apuntan al modelo real."""

    def test_la_bateria_usa_los_settings_de_pruebas(self):
        self.assertEqual(settings.SETTINGS_MODULE, '_core.settings_test')
        self.assertEqual(settings.GAME_MASTER, 'narrator.fake.FakeGameMaster')
        self.assertIn('.invalid', settings.OLLAMA_BASE_URL)
        self.assertEqual(settings.OLLAMA_API_KEY, '')
        self.assertEqual((settings.TURNSTILE_SITE_KEY, settings.TURNSTILE_SECRET_KEY), ('', ''))

    def test_los_settings_normales_no_miran_la_linea_de_comandos(self):
        source = (settings.BASE_DIR / '_core' / 'settings.py').read_text(encoding='utf-8')
        self.assertNotIn('sys.argv', source)


class DatabaseUrlTests(SimpleTestCase):
    def test_url_completa(self):
        db = database_from_url('postgres://eldoria:cl%40ve@db.example.com:5433/partidas?sslmode=require')
        self.assertEqual(db['ENGINE'], 'django.db.backends.postgresql')
        self.assertEqual((db['NAME'], db['USER'], db['PASSWORD'], db['HOST'], db['PORT']),
                         ('partidas', 'eldoria', 'cl@ve', 'db.example.com', '5433'))
        self.assertEqual(db['OPTIONS'], {'sslmode': 'require'})
        self.assertTrue(db['CONN_HEALTH_CHECKS'])

    def test_url_minima(self):
        db = database_from_url('postgresql://localhost/eldoria')
        self.assertEqual((db['NAME'], db['USER'], db['PORT'], db['OPTIONS']), ('eldoria', '', '', {}))

    def test_urls_no_validas(self):
        for url in ('mysql://u:p@h/db', 'sqlite:///db.sqlite3', 'postgres://u:p@h:5432/'):
            with self.subTest(url=url), self.assertRaises(ImproperlyConfigured):
                database_from_url(url)

    def test_entero_no_valido(self):
        with mock.patch.dict(os.environ, {'DJANGO_EMAIL_PORT': 'veinticinco'}):
            with self.assertRaises(ImproperlyConfigured):
                env_int('DJANGO_EMAIL_PORT', 587)


class ProductionSettingsTests(SimpleTestCase):
    """S8: la configuración de producción sale entera del entorno."""

    def test_produccion(self):
        values = settings_with(PRODUCTION_ENV)
        self.assertEqual(values['secure_cookies'], [True, True])
        self.assertTrue(values['ssl_redirect'])
        self.assertEqual(values['hsts'], 3600)
        self.assertEqual(values['proxy_header'], ['HTTP_X_FORWARDED_PROTO', 'https'])
        self.assertEqual(values['trusted'], ['https://eldoria.example.com'])
        self.assertTrue(values['cache'].endswith('DatabaseCache'))
        self.assertTrue(values['mailer']['BACKEND'].endswith('smtp.EmailBackend'))
        self.assertEqual({k: values['mailer']['OPTIONS'][k] for k in ('host', 'port', 'use_tls', 'use_ssl')},
                         {'host': 'smtp.example.com', 'port': 465, 'use_tls': False, 'use_ssl': True})
        self.assertEqual((values['db']['ENGINE'], values['db']['HOST'], values['db']['PASSWORD']),
                         ('django.db.backends.postgresql', 'db.example.com', 'cl@ve'))
        self.assertEqual(values['turnstile'], ['0x4AAAAAAA-clave-de-ejemplo', True, 12])

    def test_turnstile_pide_las_dos_claves(self):
        with self.assertRaises(subprocess.CalledProcessError) as error:
            settings_with({**PRODUCTION_ENV, 'TURNSTILE_SECRET_KEY': ''})
        self.assertIn('Turnstile necesita las dos claves', error.exception.stderr)

    def test_desarrollo(self):
        values = settings_with({'DJANGO_SECRET_KEY': 'x', 'DJANGO_HTTPS': 'False', 'DJANGO_CACHE': 'local',
                                'DJANGO_EMAIL_HOST': '', 'DATABASE_URL': ''})
        self.assertEqual(values['secure_cookies'], [False, False])
        self.assertFalse(values['ssl_redirect'])
        self.assertEqual(values['hsts'], 0)
        self.assertTrue(values['cache'].endswith('LocMemCache'))
        self.assertTrue(values['mailer']['BACKEND'].endswith('console.EmailBackend'))
        self.assertEqual(values['db']['ENGINE'], 'django.db.backends.sqlite3')


class RequestSizeTests(TestCase):
    @override_settings(MAX_REQUEST_BYTES=1000)
    def test_una_peticion_enorme_se_rechaza_antes_de_leerla(self):
        response = self.client.post(reverse('main:set_language'), {'language': 'en'}, CONTENT_LENGTH='5000000')
        self.assertEqual(response.status_code, 413)

    @override_settings(MAX_REQUEST_BYTES=1000)
    def test_una_peticion_normal_pasa(self):
        response = self.client.post(reverse('main:set_language'), {'language': 'en', 'next': '/'})
        self.assertEqual(response.status_code, 302)

    def test_una_longitud_absurda_es_una_peticion_mal_formada(self):
        response = self.client.post(reverse('main:set_language'), {'language': 'en'}, CONTENT_LENGTH='mucho')
        self.assertEqual(response.status_code, 400)


class HealthTests(TestCase):
    url = '/salud/'

    def test_sano(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok'})
        self.assertIn('no-cache', response.headers['Cache-Control'])

    def test_sin_base_de_datos(self):
        with mock.patch('main.views.connection.cursor', side_effect=RuntimeError('caída')):
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'status': 'error', 'failed': ['database']})  # sin detalles

    def test_sin_cache(self):
        with mock.patch('main.views.cache.set', side_effect=RuntimeError('caída')):
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['failed'], ['cache'])

    def test_solo_get(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_el_balanceador_puede_preguntar_por_http(self):
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.client.get('/').status_code, 301)  # el resto sí se redirige a HTTPS


class DeployChecksTests(SimpleTestCase):
    def ids(self):
        return {m.id for m in run_checks(include_deployment_checks=True)
                if (m.id or '').startswith('main.') and not m.is_silenced()}  # como el comando check

    def setUp(self):
        patcher = mock.patch('main.checks.pending_ogl_lines', return_value=0)
        self.pending = patcher.start()
        self.addCleanup(patcher.stop)

    # Explícito: el resultado no puede depender de lo que diga el .env de quien pase las pruebas.
    @override_settings(
        DATABASES={'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': ':memory:'}},
        CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}},
        DEFAULT_FROM_EMAIL='Crónicas de Eldoria <no-reply@localhost>',
        TURNSTILE_SITE_KEY='', TURNSTILE_SECRET_KEY='',
    )
    def test_avisos_de_la_configuracion_de_desarrollo(self):
        self.assertEqual(self.ids(), {'main.W001', 'main.W002', 'main.W003', 'main.W005'})

    @override_settings(
        DATABASES={'default': {'ENGINE': 'django.db.backends.postgresql', 'NAME': 'x'}},
        CACHES={'default': {'BACKEND': 'django.core.cache.backends.db.DatabaseCache', 'LOCATION': 'django_cache'}},
        DEFAULT_FROM_EMAIL='Crónicas de Eldoria <no-reply@eldoria.example.com>',
        TURNSTILE_SITE_KEY='0x4AAAAAAA-clave-de-ejemplo', TURNSTILE_SECRET_KEY='0x4AAAAAAA-secreta-de-ejemplo',
    )
    def test_configuracion_de_produccion_sin_avisos(self):
        self.assertEqual(self.ids(), set())

    def test_la_seccion_15_incompleta_impide_publicar(self):
        self.pending.return_value = 4
        self.assertIn('main.W004', self.ids())

    @override_settings(SILENCED_SYSTEM_CHECKS=['main.W004'])
    def test_se_puede_aceptar_un_aviso_a_sabiendas(self):
        self.pending.return_value = 4
        self.assertNotIn('main.W004', self.ids())


class StaticStorageTests(SimpleTestCase):
    """F5: en producción, los `import` de los módulos JS apuntan al archivo con su huella, así que
    tras un despliegue el navegador no mezcla versiones de su caché."""

    def test_los_import_de_js_llevan_huella(self):
        from _core import settings as production
        backend = production.STORAGES['staticfiles']['BACKEND']
        self.assertEqual(backend, '_core.storage.EldoriaStaticStorage')
        with tempfile.TemporaryDirectory() as source, tempfile.TemporaryDirectory() as root:
            Path(source, 'js', 'core').mkdir(parents=True)
            Path(source, 'js', 'core', 'dom.js').write_text('export const ready = true;\n', encoding='utf-8')
            Path(source, 'js', 'main.js').write_text("import { ready } from './core/dom.js';\n", encoding='utf-8')
            with override_settings(STATICFILES_DIRS=[source], STATIC_ROOT=root,
                                   STATICFILES_FINDERS=['django.contrib.staticfiles.finders.FileSystemFinder'],
                                   STORAGES={**settings.STORAGES, 'staticfiles': {'BACKEND': backend}}):
                call_command('collectstatic', interactive=False, verbosity=0)
            paths = json.loads(Path(root, 'staticfiles.json').read_text(encoding='utf-8'))['paths']
            main = Path(root, paths['js/main.js']).read_text(encoding='utf-8')
        dom = paths['js/core/dom.js'].removeprefix('js/')
        self.assertRegex(dom, r'^core/dom\.[0-9a-f]{12}\.js$')
        self.assertIn(f'from "./{dom}"', main)
        self.assertFalse(re.search(r"from ['\"]\./core/dom\.js['\"]", main))


class LicenseTests(TestCase):
    """H8: la OGL se publica con el proyecto y se puede leer desde cualquier página."""

    def test_el_archivo_tiene_la_licencia_entera(self):
        text = (settings.BASE_DIR / 'LICENSE-OGL.txt').read_text(encoding='utf-8')
        self.assertIn('OPEN GAME LICENSE Version 1.0a', text)
        for number in range(1, 16):
            self.assertRegex(text, rf'(?m)^{number}\. ')
        self.assertIn('Open Game License v 1.0a Copyright 2000, Wizards of the Coast, Inc.', text)
        self.assertTrue(text.rstrip().endswith('END OF LICENSE'))

    def test_la_pagina_muestra_la_licencia_y_el_pie_la_enlaza(self):
        response = self.client.get(reverse('main:license'))
        self.assertContains(response, 'OPEN GAME LICENSE Version 1.0a')
        self.assertContains(response, '15. COPYRIGHT NOTICE')
        self.assertContains(self.client.get('/'), f'href="{reverse("main:license")}"')
