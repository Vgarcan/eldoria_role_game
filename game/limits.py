"""Límites de uso (S1, B7): llamadas simultáneas al modelo (en total y por jugador), acciones por
jugador, intentos de narrar un turno y partidas nuevas.

Se apoyan en la base de datos, así que valen aunque haya varios procesos del servidor.
"""
from __future__ import annotations

import time
import uuid
from contextlib import contextmanager
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy, ngettext_lazy

from .models import Campaign, ModelSlot, Turn

SLOT_POLL = 0.25  # segundos entre intentos de coger plaza
# Intentos fallidos de narrar un turno antes de dar solo los hechos, sin volver a llamar al modelo
# (B7): así «Reintentar narración» no puede ocupar el modelo sin fin. PROVISIONAL.
MAX_NARRATION_ATTEMPTS = 5

TOO_FAST = gettext_lazy('Vas demasiado rápido: espera un momento antes de tu siguiente acción.')
DAILY_LIMIT = ngettext_lazy(
    'Has llegado al límite de %(n)d acción en 24 horas. Vuelve más tarde.',
    'Has llegado al límite de %(n)d acciones en 24 horas. Vuelve más tarde.',
    'n',
)
CAMPAIGN_LIMIT = ngettext_lazy(
    'Has creado %(n)d partida en las últimas 24 horas, que es el máximo. Vuelve más tarde.',
    'Has creado %(n)d partidas en las últimas 24 horas, que es el máximo. Vuelve más tarde.',
    'n',
)


class ModelBusy(Exception):
    """No hay plaza libre para llamar al modelo dentro de la espera permitida. `own` dice si es
    porque el jugador ya tiene todas las que le tocan (su llamada anterior aún no ha terminado)."""

    def __init__(self, message: str, own: bool = False):
        super().__init__(message)
        self.own = own


def _slot_lease() -> timedelta:
    # Más que el plazo de una operación: una plaza solo caduca si su proceso murió.
    return timedelta(seconds=settings.OLLAMA_TIMEOUT + 30)


def _take_slot(limit: int, token: str, player_id: int | None) -> int | str:
    """Número de la plaza reservada, o por qué no se ha podido: 'own' (el jugador ya tiene las
    suyas) o 'full' (todas ocupadas)."""
    per_player = settings.OLLAMA_MAX_PER_PLAYER
    with transaction.atomic():
        now = timezone.now()
        if player_id is not None and per_player:
            # Bloquea al jugador: dos peticiones suyas no pueden contar sus plazas a la vez y
            # coger las dos la última que le queda (en SQLite ya lo hace la transacción IMMEDIATE).
            list(get_user_model().objects.select_for_update().filter(pk=player_id).values_list('pk'))
            if ModelSlot.objects.filter(player_id=player_id, until__gte=now).count() >= per_player:
                return 'own'
        free = Q(until__isnull=True) | Q(until__lt=now)
        for number in range(1, limit + 1):
            # Una sola sentencia: dos procesos no pueden quedarse con la misma plaza.
            if ModelSlot.objects.filter(free, pk=number).update(holder=token, until=now + _slot_lease(),
                                                                 player_id=player_id):
                return number
    return 'full'


@contextmanager
def model_slot(gm, player_id: int | None = None):
    """Reserva una plaza mientras dura una llamada al modelo.

    Solo para los Maestros de Juego que llaman a un modelo (`calls_model`); el falso pasa sin
    reservar. Un jugador no ocupa más de `OLLAMA_MAX_PER_PLAYER` plazas a la vez, aunque juegue
    en varias partidas (B7). Espera hasta `OLLAMA_QUEUE_WAIT` segundos y, si no hay plaza, lanza
    ModelBusy. La reserva se hace en una transacción corta; la llamada, fuera de ella.
    """
    if not getattr(gm, 'calls_model', False):
        yield
        return
    limit = max(1, settings.OLLAMA_MAX_CONCURRENT)
    ModelSlot.objects.bulk_create([ModelSlot(pk=n) for n in range(1, limit + 1)], ignore_conflicts=True)
    token = uuid.uuid4().hex
    give_up = time.monotonic() + max(0.0, settings.OLLAMA_QUEUE_WAIT)
    while True:
        taken = _take_slot(limit, token, player_id)
        if isinstance(taken, int):
            break
        if time.monotonic() >= give_up:
            if taken == 'own':
                raise ModelBusy('El jugador ya tiene todas sus plazas del modelo', own=True)
            raise ModelBusy(f'Las {limit} plazas del modelo están ocupadas')
        time.sleep(SLOT_POLL)
    try:
        yield
    finally:
        ModelSlot.objects.filter(pk=taken, holder=token).update(holder='', until=None, player=None)


def turn_limit_reason(owner_id: int, source: str = Turn.Source.TEXT) -> str | None:
    """Motivo para no aceptar otra acción de este jugador ahora (o None).

    Cuenta las acciones de todas sus partidas, también las rechazadas: un envío en bucle se frena
    aunque cada intento falle. Las escritas (`GAME_TURNS_PER_…`) y las de los botones
    (`GAME_ACTIONS_PER_…`, B7) tienen límites aparte: las de los botones no llaman al modelo y se
    hacen más seguidas.
    """
    turns = Turn.objects.filter(campaign__owner_id=owner_id, source=source)
    now = timezone.now()
    if source == Turn.Source.TEXT:
        per_minute, per_day = settings.GAME_TURNS_PER_MINUTE, settings.GAME_TURNS_PER_DAY
    else:
        per_minute, per_day = settings.GAME_ACTIONS_PER_MINUTE, settings.GAME_ACTIONS_PER_DAY
    if per_minute and turns.filter(created_at__gte=now - timedelta(minutes=1)).count() >= per_minute:
        return str(TOO_FAST)
    if per_day and turns.filter(created_at__gte=now - timedelta(days=1)).count() >= per_day:
        return DAILY_LIMIT % {'n': per_day}
    return None


def campaign_limit_reason(owner_id: int) -> str | None:
    """Motivo para no dejar crear otra partida ahora (o None): como mucho `GAME_CAMPAIGNS_PER_DAY`
    en 24 horas (B7). Cada partida nueva son filas nuevas en la base de datos."""
    per_day = settings.GAME_CAMPAIGNS_PER_DAY
    since = timezone.now() - timedelta(days=1)
    if per_day and Campaign.objects.filter(owner_id=owner_id, created_at__gte=since).count() >= per_day:
        return CAMPAIGN_LIMIT % {'n': per_day}
    return None
