"""Vistas generales del sitio: landing, páginas públicas, cambio de idioma, salud y la entrada
(Turnstile)."""
import ipaddress
import logging
import re
from functools import cache as memoize
from urllib.parse import urlsplit

from allauth.account.adapter import get_adapter
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils.cache import add_never_cache_headers
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from . import turnstile
from .language import remember_language, supported_language

logger = logging.getLogger(__name__)


def landing(request):
    return render(request, 'main/landing.html')


@memoize
def license_paragraphs() -> tuple[str, ...]:
    """Párrafos de LICENSE-OGL.txt desde el título de la licencia (sin las notas internas del
    principio). El archivo va cortado a 80 columnas: aquí se une cada párrafo para que fluya en
    cualquier pantalla; los títulos («15. COPYRIGHT NOTICE») y las notas entre corchetes, aparte."""
    text = (settings.BASE_DIR / 'LICENSE-OGL.txt').read_text(encoding='utf-8')
    text = text[text.index('OPEN GAME LICENSE Version 1.0a'):]
    paragraphs = []
    for block in re.split(r'\n\s*\n', text.strip()):
        current = []
        for line in (line.strip() for line in block.splitlines()):
            if current and (line.startswith('[') or current[-1].isupper()):
                paragraphs.append(' '.join(current))
                current = []
            current.append(line)
        paragraphs.append(' '.join(current))
    return tuple(paragraphs)


def ogl_license(request):
    """Texto de la OGL 1.0a con su Sección 15 (H8): la licencia exige acompañar al contenido."""
    return render(request, 'main/license.html', {'paragraphs': license_paragraphs()})


@never_cache
@require_GET
def health(request):
    """Comprobación de salud para el balanceador o la monitorización: 200 si la base de datos y
    la caché responden, 503 si no. No llama al modelo ni da detalles de los fallos (van al registro)."""
    failures = []
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
    except Exception:  # noqa: BLE001 - cualquier fallo de la base de datos es «no sano»
        logger.exception('Comprobación de salud: la base de datos no responde')
        failures.append('database')
    try:
        cache.set('health', 'ok', 5)
        if cache.get('health') != 'ok':
            raise RuntimeError('la caché no devuelve lo guardado')
    except Exception:  # noqa: BLE001
        logger.exception('Comprobación de salud: la caché no responde')
        failures.append('cache')
    if failures:
        return JsonResponse({'status': 'error', 'failed': failures}, status=503)
    return JsonResponse({'status': 'ok'})


@require_POST
def set_language(request):
    """Selector de la cabecera. Con sesión iniciada también cambia el idioma del perfil."""
    next_url = request.POST.get('next', '')
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        next_url = '/'
    response = redirect(next_url)
    language = supported_language(request.POST.get('language'))
    if language is None:
        return response
    user = request.user
    if user.is_authenticated and user.language != language:
        user.language = language
        user.save(update_fields=['language'])
    return remember_language(response, language)


# --- La entrada (Turnstile, main/turnstile.py) ---------------------------------------------------

def _same_site_path(url: str, request) -> str | None:
    """`url` como ruta de esta web, o None si lleva a otra (también «//otra.example»)."""
    if not url or not url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()},
                                                      require_https=request.is_secure()):
        return None
    parts = urlsplit(url)
    if not parts.path.startswith('/') or parts.path.startswith('//'):
        return None
    return parts.path + (f'?{parts.query}' if parts.query else '')


def gate_page(request):
    """La pantalla de carga: la sirve TurnstileGateMiddleware a quien navega sin paso. Al pasar,
    el navegador vuelve a pedir la misma página; si llegó enviando un formulario, la de antes."""
    if request.method in ('GET', 'HEAD'):
        next_path = _same_site_path(request.get_full_path(), request)
    else:
        next_path = _same_site_path(request.headers.get('Referer', ''), request)
    context = {
        'site_key': settings.TURNSTILE_SITE_KEY,
        'action': turnstile.ACTION,
        'script_url': turnstile.SCRIPT_URL,
        'widget_language': get_language() or settings.LANGUAGE_CODE,
        'next_path': next_path or '/',
    }
    response = render(request, 'main/gate.html', context, status=403)
    add_never_cache_headers(response)
    response['X-Robots-Tag'] = 'noindex'
    return response


def _client_ip(request) -> str | None:
    try:
        return get_adapter(request).get_client_ip(request)  # la misma regla que los límites de allauth
    except PermissionDenied:
        return None


def _is_public(ip: str | None) -> bool:
    try:
        return bool(ip) and ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


@never_cache
@require_POST
def turnstile_pass(request):
    """La pantalla de carga manda aquí el token de Turnstile. Si Cloudflare lo confirma, da el paso
    (cookie firmada). Responde JSON: `ok` y, si no, `problem` (busy, bad_token, rejected, unavailable)."""
    if not turnstile.enabled():
        return JsonResponse({'ok': True})
    ip = _client_ip(request)
    if turnstile.too_many_checks(ip):
        return JsonResponse({'ok': False, 'problem': 'busy'}, status=429)
    # La IP solo se manda si es la del visitante: detrás de un proxy sin configurar sería la del proxy.
    verdict = turnstile.verify(request.POST.get('token', ''), ip if _is_public(ip) else None)
    if not verdict.ok:
        return JsonResponse({'ok': False, 'problem': verdict.problem},
                            status=503 if verdict.problem == 'unavailable' else 400)
    response = JsonResponse({'ok': True})
    turnstile.give_pass(response)
    return response
