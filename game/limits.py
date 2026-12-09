"""Límites de uso del Maestro de Juego (S1): llamadas simultáneas al modelo y acciones por jugador.

Los dos se apoyan en la base de datos, así que valen aunque haya varios procesos del servidor.
"""
from __future__ import annotations

import time
import uuid
from contextlib import contextmanager
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy, ngettext_lazy

from .models import ModelSlot, Turn

SLOT_POLL = 0.25  # segundos entre intentos de coger plaza

TOO_FAST = gettext_lazy('Vas demasiado rápido: espera un momento antes de tu siguiente acción.')
DAILY_LIMIT = ngettext_lazy(
    'Has llegado al límite de %(n)d acción en 24 horas. Vuelve más tarde.',
    'Has llegado al límite de %(n)d acciones en 24 horas. Vuelve más tarde.',
    'n',
)


class ModelBusy(Exception):
    """No hay plaza libre para llamar al modelo dentro de la espera permitida."""


def _slot_lease() -> timedelta:
    # Más que el plazo de una operación: una plaza solo caduca si su proceso murió.
    return timedelta(seconds=settings.OLLAMA_TIMEOUT + 30)


@contextmanager
def model_slot(gm):
    """Reserva una plaza mientras dura una llamada al modelo.

    Solo para los Maestros de Juego que llaman a un modelo (`calls_model`); el falso pasa sin
    reservar. Espera hasta `OLLAMA_QUEUE_WAIT` segundos y, si no hay plaza, lanza ModelBusy.
    """
    if not getattr(gm, 'calls_model', False):
        yield
        return
    limit = max(1, settings.OLLAMA_MAX_CONCURRENT)
    ModelSlot.objects.bulk_create([ModelSlot(pk=n) for n in range(1, limit + 1)], ignore_conflicts=True)
    token = uuid.uuid4().hex
    give_up = time.monotonic() + max(0.0, settings.OLLAMA_QUEUE_WAIT)
    while True:
        now = timezone.now()
        free = Q(until__isnull=True) | Q(until__lt=now)
        for number in range(1, limit + 1):
            # Una sola sentencia: dos procesos no pueden quedarse con la misma plaza.
            if ModelSlot.objects.filter(free, pk=number).update(holder=token, until=now + _slot_lease()):
                try:
                    yield
                finally:
                    ModelSlot.objects.filter(pk=number, holder=token).update(holder='', until=None)
                return
        if time.monotonic() >= give_up:
            raise ModelBusy(f'Las {limit} plazas del modelo están ocupadas')
        time.sleep(SLOT_POLL)


def turn_limit_reason(owner_id: int) -> str | None:
    """Motivo para no aceptar otra acción de este jugador ahora (o None).

    Cuenta las acciones de texto de todas sus partidas, también las rechazadas: un envío en bucle
    se frena aunque cada intento falle. Las de los botones (moverse, comerciar) no cuentan: no
    llaman al modelo.
    """
    turns = Turn.objects.filter(campaign__owner_id=owner_id, source=Turn.Source.TEXT)
    now = timezone.now()
    per_minute, per_day = settings.GAME_TURNS_PER_MINUTE, settings.GAME_TURNS_PER_DAY
    if per_minute and turns.filter(created_at__gte=now - timedelta(minutes=1)).count() >= per_minute:
        return str(TOO_FAST)
    if per_day and turns.filter(created_at__gte=now - timedelta(days=1)).count() >= per_day:
        return DAILY_LIMIT % {'n': per_day}
    return None
