"""Vistas generales del sitio: landing, páginas públicas y cambio de idioma."""
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .language import remember_language, supported_language


def landing(request):
    return render(request, 'main/landing.html')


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
