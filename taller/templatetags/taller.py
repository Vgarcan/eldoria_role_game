from django import template

from taller.access import can, can_enter

register = template.Library()


@register.filter
def can_enter_taller(user):
    """Para enseñar el enlace al taller solo a quien puede entrar."""
    return can_enter(user)


@register.filter
def has_perm(user, perm):
    return can(user, perm)


@register.filter
def asset_kind(asset):
    from world.forms import ASSET_KINDS
    return dict(ASSET_KINDS).get(getattr(asset, 'kind', ''), '')


@register.filter
def mechanics(item):
    """La mecánica del manual de un arma, armadura o escudo: «1d8 · a dos manos», «CA +5»."""
    from taller.forms import mechanics_text
    return mechanics_text(getattr(item, 'kind', ''), getattr(item, 'base', ''))
