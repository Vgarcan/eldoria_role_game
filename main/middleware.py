"""Middleware propio: tamaño máximo de petición, idioma de cada petición y la entrada (Turnstile)."""
from django.conf import settings
from django.http import HttpResponse
from django.middleware.locale import LocaleMiddleware
from django.utils import translation
from django.utils.translation import gettext as _

from . import turnstile
from .language import language_from_request
from .views import gate_page


class RequestSizeLimitMiddleware:
    """Rechaza con 413 una petición que anuncia un cuerpo mayor que `MAX_REQUEST_BYTES`.

    Django limita los campos de formulario, pero no el total con archivos: sin esto, una subida
    enorme se escribiría entera en disco antes de que la foto de perfil la rechace. El servidor
    web debería tener además su propio límite (guía operativa, sección 15).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            length = int(request.META.get('CONTENT_LENGTH') or 0)
        except ValueError:
            return HttpResponse(status=400)
        if length > settings.MAX_REQUEST_BYTES:
            return HttpResponse('Petición demasiado grande.', status=413, content_type='text/plain; charset=utf-8')
        return self.get_response(request)


class BrowserLanguageMiddleware(LocaleMiddleware):
    """Como LocaleMiddleware (cabeceras Vary y Content-Language), pero con nuestra regla.

    Va después de AuthenticationMiddleware: necesita `request.user` para usar el idioma del perfil.
    """

    def process_request(self, request):
        translation.activate(language_from_request(request))
        request.LANGUAGE_CODE = translation.get_language()


def is_navigation(request) -> bool:
    """¿Es el navegador abriendo una página (no un fetch ni un script)? `Sec-Fetch-Mode` lo dice en
    los navegadores de hoy; en los demás, que pida HTML y no sea un fetch nuestro (X-Requested-With)."""
    mode = request.headers.get('Sec-Fetch-Mode')
    if mode is not None:
        return mode == 'navigate'
    return 'X-Requested-With' not in request.headers and 'text/html' in request.headers.get('Accept', '')


class TurnstileGateMiddleware:
    """La entrada a la web (main/turnstile.py). Sin claves de Turnstile no hace nada.

    Quien no trae paso: si navega, ve la pantalla de carga (403, sin caché), que lo comprueba y
    después carga la página; si es un fetch, un formulario enviado por JS o un cliente sin
    navegador, un 403 corto. Va después del idioma (la pantalla sale en el del visitante) y del
    CSRF (la pantalla lleva su token para mandar el resultado).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not turnstile.enabled() or turnstile.is_exempt(request.path_info) or turnstile.has_pass(request):
            return self.get_response(request)
        if is_navigation(request):
            return gate_page(request)
        return HttpResponse(_('Vuelve a cargar la página para seguir.'), status=403,
                            content_type='text/plain; charset=utf-8')
