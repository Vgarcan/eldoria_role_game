"""Vistas generales del sitio: landing, páginas públicas, cambio de idioma y salud."""
import logging
import re
from functools import cache as memoize

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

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
