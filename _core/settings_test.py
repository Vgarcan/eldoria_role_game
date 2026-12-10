"""Settings de la batería de pruebas (S14).

`manage.py test` los elige solo (ver manage.py); también se pueden pedir con
`--settings=_core.settings_test`. Parten de los normales y cambian únicamente lo necesario
para que las pruebas sean rápidas, deterministas y nunca toquen servicios reales.
"""
import os

# Las pruebas no necesitan la clave real: si no hay una en el entorno o en .env, vale esta.
os.environ.setdefault('DJANGO_SECRET_KEY', 'solo-para-pruebas-no-usar-en-ningun-servidor')

from .env import database_from_url  # noqa: E402
from .settings import *  # noqa: E402, F403
from .settings import LOGGING  # noqa: E402
from .settings import STORAGES as PRODUCTION_STORAGES  # noqa: E402

# Base de datos de las pruebas: SQLite (rápida) salvo con TEST_DATABASE_URL, que permite pasar la
# batería, incluidas las pruebas de concurrencia de game/test_postgres.py, contra PostgreSQL sin
# cambiar la base de datos de desarrollo. Django crea y borra su propia base test_<nombre>.
if os.getenv('TEST_DATABASE_URL', '').strip():
    DATABASES = {'default': database_from_url(os.environ['TEST_DATABASE_URL'])}
else:  # aunque .env tenga DATABASE_URL: las pruebas no dependen de la base de datos de desarrollo
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3',  # noqa: F405
                             'OPTIONS': {'transaction_mode': 'IMMEDIATE', 'timeout': 20}}}

# Nunca el modelo real, aunque .env configure Ollama. Si algo intentara llamarlo, esta URL no
# resuelve. Las pruebas del adaptador simulan las respuestas.
GAME_MASTER = 'narrator.fake.FakeGameMaster'
OLLAMA_BASE_URL = 'http://ollama.invalid:11434'
OLLAMA_API_KEY = ''

# Sin Turnstile, aunque .env tenga las claves: las pruebas no pasan por la pantalla de carga ni
# llaman a Cloudflare. Se prueba con override_settings y respuestas simuladas (main/test_turnstile.py).
TURNSTILE_SITE_KEY = TURNSTILE_SECRET_KEY = ''

# PBKDF2 hace lentas las pruebas que crean usuarios.
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

# Hay pruebas que crean muchos turnos seguidos; el límite se prueba con override_settings.
GAME_TURNS_PER_MINUTE = GAME_TURNS_PER_DAY = 0
GAME_ACTIONS_PER_MINUTE = GAME_ACTIONS_PER_DAY = GAME_CAMPAIGNS_PER_DAY = 0

# El cliente de pruebas no envía Accept-Language: la batería comprueba los textos en español.
# La regla real (inglés por defecto) se prueba en main/test_i18n.py.
LANGUAGE_FALLBACK = 'es'

# Caché propia de cada proceso, aunque .env pida la compartida (no hace falta crear su tabla).
CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}

# Las pruebas no ejecutan collectstatic; el manifiesto de producción exige sus archivos
# versionados y rompería las vistas que usan {% static %}.
STORAGES = {
    **PRODUCTION_STORAGES,
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}

# Las pruebas provocan errores a propósito: que no ensucien la salida. assertLogs sigue
# funcionando porque añade su propio manejador.
LOGGING['handlers']['console']['level'] = 'CRITICAL'
