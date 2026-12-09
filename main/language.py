"""Idioma de cada visita: español o inglés.

Orden (decisión de producto):
1. Usuario con sesión iniciada: el idioma de su perfil (`User.language`). Manda en todo:
   la web y el Maestro de Juego.
2. Cookie de idioma: la escribe el selector de la cabecera (también sin sesión).
3. Navegador (Accept-Language), en su orden de preferencia: «fr, es;q=0.8» → español,
   porque el usuario entiende español.
4. Si no acepta ninguno de los dos, inglés (LANGUAGE_FALLBACK).
"""
from django.conf import settings
from django.utils import translation
from django.utils.translation.trans_real import parse_accept_lang_header

ONE_YEAR = 365 * 24 * 60 * 60


def supported_language(code) -> str | None:
    if not code:
        return None
    try:
        return translation.get_supported_language_variant(code)
    except LookupError:
        return None


def language_from_request(request) -> str:
    user = getattr(request, 'user', None)
    if user is not None and user.is_authenticated and (language := supported_language(user.language)):
        return language
    if language := supported_language(request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)):
        return language
    for code, _quality in parse_accept_lang_header(request.META.get('HTTP_ACCEPT_LANGUAGE', '')):
        if code == '*':
            break
        if language := supported_language(code):
            return language
    return settings.LANGUAGE_FALLBACK


def remember_language(response, language):
    """Guarda el idioma en la cookie: el navegador lo conserva también tras cerrar sesión."""
    response.set_cookie(
        settings.LANGUAGE_COOKIE_NAME, language,
        max_age=settings.LANGUAGE_COOKIE_AGE or ONE_YEAR,
        path=settings.LANGUAGE_COOKIE_PATH, domain=settings.LANGUAGE_COOKIE_DOMAIN,
        secure=settings.LANGUAGE_COOKIE_SECURE, httponly=settings.LANGUAGE_COOKIE_HTTPONLY,
        samesite=settings.LANGUAGE_COOKIE_SAMESITE or 'Lax',
    )
    return response
