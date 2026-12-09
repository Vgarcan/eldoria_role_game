"""Idioma de cada petición: español o inglés según el navegador.

Regla (decisión de producto): si el navegador acepta español, todo en español; si no, en
inglés. Se respeta el orden de preferencia de Accept-Language («fr, es;q=0.8» → español,
porque el usuario entiende español). Si algún día hay un selector de idioma, la cookie
de idioma de Django (LANGUAGE_COOKIE_NAME) manda sobre el navegador.
"""
from django.conf import settings
from django.middleware.locale import LocaleMiddleware
from django.utils import translation
from django.utils.translation.trans_real import parse_accept_lang_header


def _supported(code):
    try:
        return translation.get_supported_language_variant(code)
    except LookupError:
        return None


def language_from_request(request) -> str:
    cookie = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)
    if cookie and (language := _supported(cookie)):
        return language
    for code, _quality in parse_accept_lang_header(request.META.get('HTTP_ACCEPT_LANGUAGE', '')):
        if code == '*':
            break
        if language := _supported(code):
            return language
    return settings.LANGUAGE_FALLBACK


class BrowserLanguageMiddleware(LocaleMiddleware):
    """Como LocaleMiddleware (cabeceras Vary y Content-Language), pero con nuestra regla."""

    def process_request(self, request):
        translation.activate(language_from_request(request))
        request.LANGUAGE_CODE = translation.get_language()
