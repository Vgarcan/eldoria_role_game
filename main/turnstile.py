"""Cloudflare Turnstile: la entrada a la web.

Quien llega sin «paso» ve una pantalla de carga (main/gate.html) mientras Turnstile comprueba, sin
que se vea nada, que es una persona. El navegador manda el resultado a `/paso/`, el servidor lo
confirma con Cloudflare (`verify`) y da el paso: una cookie firmada que vale
`TURNSTILE_PASS_HOURS`. Después, la pantalla carga la página que se pidió.

Sin claves (desarrollo, pruebas) no hay comprobación. Nunca se escribe la clave secreta en el
registro ni se manda al navegador. Guía operativa, sección 15.
"""
import http.client
import json
import logging
from dataclasses import dataclass
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache
from django.urls import reverse

logger = logging.getLogger(__name__)

SCRIPT_URL = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
SITEVERIFY_URL = 'https://challenges.cloudflare.com/turnstile/v0/siteverify'
ACTION = 'entrada'  # la del widget; Cloudflare la devuelve y se compara
MAX_TOKEN_LEN = 2048  # lo más largo que da Turnstile
MAX_RESPONSE_BYTES = 64 * 1024
VERIFY_TIMEOUT = 5  # segundos esperando a Cloudflare

PASS_COOKIE = 'eldoria_paso'
PASS_SALT = 'main.turnstile.paso'

# Claves de prueba de Cloudflare: dejan pasar (o no) a todos, en cualquier dominio. En producción, no.
TEST_KEY_PREFIXES = ('1x0000', '2x0000', '3x0000')

# Lo que no pasa por la entrada: la comprobación de salud (el balanceador no ejecuta JS) y la propia
# verificación. Los estáticos tampoco: los sirve WhiteNoise (o runserver) antes de llegar aquí.
EXEMPT_PATHS = ('/salud/',)

# Errores de Cloudflare que no son culpa del visitante sino de la configuración o del servicio.
SERVICE_ERRORS = {'missing-input-secret', 'invalid-input-secret', 'bad-request', 'internal-error'}


def enabled() -> bool:
    return bool(settings.TURNSTILE_SITE_KEY and settings.TURNSTILE_SECRET_KEY)


def uses_test_keys() -> bool:
    return settings.TURNSTILE_SITE_KEY.startswith(TEST_KEY_PREFIXES) or \
        settings.TURNSTILE_SECRET_KEY.startswith(TEST_KEY_PREFIXES)


def is_exempt(path: str) -> bool:
    return (path in EXEMPT_PATHS or path == reverse('main:turnstile_pass')
            or path.startswith('/' + settings.STATIC_URL.strip('/') + '/'))


# --- El paso -------------------------------------------------------------------------------------

def pass_seconds() -> int:
    return settings.TURNSTILE_PASS_HOURS * 3600


def has_pass(request) -> bool:
    """¿Trae una cookie de paso firmada por nosotros y aún vigente?"""
    value = request.get_signed_cookie(PASS_COOKIE, default=None, salt=PASS_SALT, max_age=pass_seconds())
    return value is not None


def give_pass(response) -> None:
    response.set_signed_cookie(
        PASS_COOKIE, '1', salt=PASS_SALT, max_age=pass_seconds(),
        secure=settings.SESSION_COOKIE_SECURE, httponly=True, samesite='Lax',
    )


# --- Límite de comprobaciones por IP --------------------------------------------------------------

def too_many_checks(ip: str | None) -> bool:
    """Cada comprobación es una llamada a Cloudflare que ocupa al servidor: una IP que manda
    `TURNSTILE_VERIFY_PER_MINUTE` en un minuto tiene que esperar. Los que ya tienen paso no lo notan.
    Detrás de un proxy, la IP sale como en allauth (ALLAUTH_TRUSTED_PROXY_COUNT; auditoría, P6)."""
    limit = settings.TURNSTILE_VERIFY_PER_MINUTE
    if not limit or not ip:
        return False
    key = f'turnstile:{ip}'
    if cache.add(key, 1, 60):
        return False
    try:
        return cache.incr(key) > limit
    except ValueError:  # caducó entre add e incr
        cache.add(key, 1, 60)
        return False


# --- Verificación con Cloudflare ------------------------------------------------------------------

@dataclass(frozen=True)
class Verdict:
    ok: bool
    problem: str = ''  # 'bad_token' | 'rejected' | 'unavailable'
    codes: tuple[str, ...] = ()


def verify(token: str, remote_ip: str | None = None) -> Verdict:
    """Pregunta a Cloudflare si el token del widget es bueno. Solo lo da por bueno con `success`
    y, si Cloudflare la devuelve, con nuestra acción. Cada token vale una vez y 5 minutos."""
    if not token or len(token) > MAX_TOKEN_LEN:
        return Verdict(False, 'bad_token')
    fields = {'secret': settings.TURNSTILE_SECRET_KEY, 'response': token}
    if remote_ip:
        fields['remoteip'] = remote_ip
    request = Request(SITEVERIFY_URL, data=urlencode(fields).encode(), method='POST',
                      headers={'Content-Type': 'application/x-www-form-urlencoded'})
    try:
        with urlopen(request, timeout=VERIFY_TIMEOUT) as response:  # noqa: S310 - URL fija de Cloudflare
            raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError('respuesta demasiado grande')
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError('la respuesta no es un objeto')
    except (URLError, TimeoutError, OSError, http.client.HTTPException, ValueError) as error:
        logger.warning('Turnstile: no se pudo confirmar con Cloudflare (%s)', type(error).__name__)
        return Verdict(False, 'unavailable')

    codes = tuple(str(code)[:64] for code in (body.get('error-codes') or [])[:8])
    if body.get('success') is not True:
        if SERVICE_ERRORS.intersection(codes):
            logger.error('Turnstile: Cloudflare rechaza la comprobación por la configuración: %s', ', '.join(codes))
            return Verdict(False, 'unavailable', codes)
        return Verdict(False, 'rejected', codes)
    action = body.get('action')
    if action is not None and action != ACTION:  # las claves de prueba no la devuelven
        logger.warning('Turnstile: token de otra acción (%s)', str(action)[:32])
        return Verdict(False, 'rejected', ('wrong-action',))
    return Verdict(True)
