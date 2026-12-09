"""Textos que el JS escribe en la página, traducidos en el servidor.

base.html los deja en <script type="application/json" id="ui-strings"> con {% ui_strings %}
y static/js/core/i18n.js los lee con t('clave'). Añadir aquí cualquier texto nuevo del JS.
"""
from django.utils.translation import gettext_lazy as _

JS_STRINGS = {
    'gm': _('Maestro de Juego'),
    'you': _('Tú'),
    'gmWriting': _('Las reglas deciden y el Maestro de Juego escribe'),
    'foldScene': _('Plegar la escena'),
    'unfoldScene': _('Desplegar la escena'),
    'raceHumano': _('Elige dos atributos distintos: +1 a cada uno.'),
    'raceElfo': _('Elige Mente o Destreza: +2.'),
    'raceSemielfo': _('Ya tienes +1 a Destreza; elige otro atributo para el segundo +1.'),
}
