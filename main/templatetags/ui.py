"""Etiquetas de interfaz compartidas por todas las apps."""
from django import template
from django.utils.html import format_html, json_script
from django.utils.translation import gettext, pgettext

register = template.Library()


@register.simple_tag
def icon(name, extra_class='', label=''):
    """Icono del sprite SVG (main/partials/_icons.html).

    Decorativo por defecto (aria-hidden); con `label` se anuncia a lectores de pantalla.
    """
    classes = f'icon icon--{name} {extra_class}'.strip()
    if label:
        return format_html(
            '<svg class="{}" role="img" aria-label="{}"><use href="#i-{}"></use></svg>',
            classes, label, name,
        )
    return format_html(
        '<svg class="{}" aria-hidden="true" focusable="false"><use href="#i-{}"></use></svg>',
        classes, name,
    )


@register.filter
def t(value, context=None):
    """Traduce un texto que llega como dato y no escrito en la plantilla.

    Para los nombres del catálogo del motor (razas, clases, armas, habilidades, monstruos),
    que tools/i18n.py añade al catálogo de traducciones. Lo desconocido se queda igual.
    `context` separa homónimos: «Mediano» raza (Halfling) frente a escudo (`|t:'escudo'`, Medium).
    """
    if not value:
        return value
    return pgettext(context, str(value)) if context else gettext(str(value))


@register.simple_tag
def ui_strings():
    """Textos del JS en el idioma actual (main/js_strings.py), como JSON seguro."""
    from main.js_strings import JS_STRINGS
    return json_script({key: str(value) for key, value in JS_STRINGS.items()}, 'ui-strings')
