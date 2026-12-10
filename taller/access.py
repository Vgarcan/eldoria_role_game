"""Quién puede usar el taller y qué puede hacer en él. Es el único sitio que lo decide.

Hoy: los permisos normales de Django sobre el contenido del mundo (`world.*`) y, para la parte
«Juego», ver las partidas (`game.view_campaign`; con `game.view_aiinvocation` y `game.view_turn`
ve también las llamadas al modelo y las narraciones). Un superusuario lo puede todo; a otra cuenta
se le da acceso con un grupo que tenga esos permisos. No hace falta que
sea del equipo (`is_staff`): si algún día los jugadores crean sus propias historias, el cambio
(por ejemplo, que cada uno solo edite lo suyo) se hace aquí, sin tocar las vistas.

Sin sesión, el taller lleva al login. Sin permiso, responde 404, como todo lo que no es tuyo.
"""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.http import Http404

# Cualquiera de estos permisos deja entrar en el taller.
ENTRY = ('world.view_place', 'world.change_place', 'world.view_asset', 'world.change_asset',
         'world.view_item', 'world.change_item', 'world.view_shop', 'world.change_shop',
         'world.view_scenario', 'world.change_scenario', 'game.view_campaign')


def can(user, perm: str) -> bool:
    return bool(user is not None and user.is_authenticated and user.is_active and user.has_perm(perm))


def can_enter(user) -> bool:
    return any(can(user, perm) for perm in ENTRY)


def taller_view(*perms: str):
    """Vista del taller que exige entrar y, además, todos estos permisos."""
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not can_enter(request.user) or not all(can(request.user, perm) for perm in perms):
                raise Http404
            return view(request, *args, **kwargs)
        return wrapper
    return decorator
