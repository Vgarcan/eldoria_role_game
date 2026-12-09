"""Filtros de presentación del juego: no calculan reglas, solo formatean datos ya resueltos."""
from django import template
from django.utils.translation import gettext as _

from engine.catalog import CLASSES, RACES, SKILLS, STARTER_KITS, WEAPONS

register = template.Library()

# Icono del blasón de cada clase (sprite main/partials/_icons.html).
CLASS_CRESTS = {
    'guerrero': 'sword', 'picaro': 'dagger', 'mago': 'staff', 'clerigo': 'sun', 'explorador': 'bow',
}

# Ilustración del POC por tipo de objeto; si no hay, se usa un icono.
_BLADES = {'daga', 'espada_corta', 'espada_larga', 'mandoble'}

ATTRIBUTE_SEGMENTS = 6  # barras de atributo: un segmento cada 3 puntos, como el POC


@register.filter
def crest(hero_class):
    return CLASS_CRESTS.get(hero_class, 'shield')


@register.filter
def signed(value):
    try:
        return f'{int(value):+d}'
    except (TypeError, ValueError):
        return value


@register.filter
def pct(value, maximum):
    """Porcentaje entero 0–100 para barras (`--fill`)."""
    try:
        value, maximum = float(value), float(maximum)
    except (TypeError, ValueError):
        return 0
    if maximum <= 0:
        return 0
    return max(0, min(100, round(value * 100 / maximum)))


@register.filter
def segments(value):
    """Lista de booleanos para pintar un atributo como segmentos rellenos."""
    try:
        filled = round(int(value) / 3)
    except (TypeError, ValueError):
        filled = 0
    filled = max(0, min(ATTRIBUTE_SEGMENTS, filled))
    return [i < filled for i in range(ATTRIBUTE_SEGMENTS)]


@register.filter
def skill_name(key):
    skill = SKILLS.get(key)
    return _(skill.name) if skill else key


@register.filter
def weapon_art(weapon_key):
    return 'imgs/items/sword.webp' if weapon_key in _BLADES else ''


@register.filter
def weapon_icon(weapon_key):
    weapon = WEAPONS.get(weapon_key or 'pelea')
    if weapon_key in ('baston',):
        return 'staff'
    if weapon and weapon.ranged:
        return 'bow'
    return 'sword'


@register.simple_tag
def race_info(key):
    race = RACES.get(key)
    return _(race.bonus_text) if race else ''


@register.simple_tag
def class_info(key):
    """Resumen mecánico de la clase para las tarjetas de creación."""
    c = CLASSES.get(key)
    if not c:
        return ''
    kit = STARTER_KITS[key]
    parts = [_('Arma inicial: %(weapon)s') % {'weapon': _(WEAPONS[kit.weapon].name).lower()}]
    if c.spellcasting:
        parts.append(_('magia arcana') if c.spellcasting == 'arcane' else _('magia divina'))
    if c.skill_bonuses:
        parts.extend(f'+{v} {_(SKILLS[k].name)}' for k, v in c.skill_bonuses.items())
    if not c.shields:
        parts.append(_('sin escudo'))
    return ' · '.join(parts)


@register.filter
def die_kind(roll):
    """Caras del dado a partir del texto `2d10 (4+7) +3 = 14` (para el estilo del dado)."""
    text = (roll or {}).get('text', '')
    head = text.split(' ', 1)[0]
    return head.split('d', 1)[1] if 'd' in head else ''


@register.filter
def roll_mod(roll):
    """Modificador de una tirada serializada (total − suma de los dados)."""
    try:
        return int(roll['total']) - sum(int(d) for d in roll['dice'])
    except (KeyError, TypeError, ValueError):
        return 0


@register.filter
def foe_label(foe):
    """Nombre de un enemigo con su número si la referencia lo lleva: `lobo_2` → «Lobo 2».

    Así dos enemigos iguales se distinguen en los botones y en el panel «A la vista».
    """
    name = _(getattr(foe, 'name', '') or '')
    suffix = (getattr(foe, 'ref', '') or '').rpartition('_')[2]
    return f'{name} {suffix}' if suffix.isdigit() else name


@register.filter
def name_t(name, hero):
    """Nombre en un evento: el del héroe tal cual; el de un enemigo, traducido («Lobo» → «Wolf»)."""
    if not name or name == getattr(hero, 'name', None):
        return name
    return _(name)


@register.filter
def numbered(label, ref):
    """Añade el número de la referencia a un nombre ya traducido: («Lobo», «lobo_2») → «Lobo 2»."""
    suffix = (ref or '').rpartition('_')[2]
    return f'{label} {suffix}' if suffix.isdigit() else label


# PROVISIONAL hasta diseñar la jornada: la aventura empieza el día 1 a las 8:00.
START_OF_ADVENTURE = 8 * 60 * 60


@register.filter
def game_clock(elapsed_seconds):
    """Día y hora de juego a partir del tiempo transcurrido: {'day': 1, 'time': '08:10'}."""
    total = START_OF_ADVENTURE + int(elapsed_seconds or 0)
    day, rest = divmod(total, 24 * 60 * 60)
    return {'day': day + 1, 'time': f'{rest // 3600:02d}:{rest % 3600 // 60:02d}'}
