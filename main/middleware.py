"""Activa el idioma de cada petición (regla completa en `main/language.py`)."""
from django.middleware.locale import LocaleMiddleware
from django.utils import translation

from .language import language_from_request


class BrowserLanguageMiddleware(LocaleMiddleware):
    """Como LocaleMiddleware (cabeceras Vary y Content-Language), pero con nuestra regla.

    Va después de AuthenticationMiddleware: necesita `request.user` para usar el idioma del perfil.
    """

    def process_request(self, request):
        translation.activate(language_from_request(request))
        request.LANGUAGE_CODE = translation.get_language()
