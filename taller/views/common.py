"""Piezas que comparten las vistas del taller."""
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.translation import gettext as _


def posted(request):
    return request.POST if request.method == 'POST' else None


def split_messages(request, panel: str) -> tuple[list, list]:
    """Los avisos de esta petición: los de arriba de la página y los del panel `panel`.

    Una acción de un panel de una ficha (un camino, un artículo de una tienda) marca sus avisos con
    `extra_tags=<panel>` y vuelve a la ficha en `#<panel>`: así se ven donde mira quien la hizo,
    y no arriba del todo, fuera de la pantalla.
    """
    shown = list(messages.get_messages(request))
    return [m for m in shown if m.extra_tags != panel], [m for m in shown if m.extra_tags == panel]


def back_to_panel(viewname: str, panel: str, **kwargs):
    return redirect(f'{reverse(viewname, kwargs=kwargs)}#{panel}')


def as_saved(obj):
    """El objeto tal como está guardado. Un formulario rechazado ya ha escrito lo enviado en su
    instancia; la página (título, vista previa, caminos, lo que se vende) se dibuja con lo que hay
    de verdad, no con eso. Con una zona a medias, dibujarla así fallaba."""
    if obj is None or obj.pk is None:
        return obj
    return type(obj)._default_manager.filter(pk=obj.pk).first() or obj


def save_form(form):
    """Guarda un formulario ya válido. Si a la vez alguien ha guardado algo que choca (la misma
    clave, el mismo artículo en la tienda), lo dice en el formulario en vez de fallar. Devuelve lo
    guardado o None."""
    try:
        with transaction.atomic():
            return form.save()
    except IntegrityError:
        form.add_error(None, _('Alguien acaba de guardar algo que choca con esto (la misma clave o el mismo '
                               'artículo). Revisa los datos y vuelve a guardar.'))
        return None
