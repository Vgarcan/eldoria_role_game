"""Juego: cómo está el servicio (el Maestro de Juego, sus plazas y sus llamadas), qué partidas se
están jugando y qué narraciones se han quedado sin contar.

Solo lee: no cambia nada ni narra. Comprobar Ollama es una petición corta de solo lectura. Nunca se
muestra la dirección del servidor (`OLLAMA_BASE_URL`) ni datos de los jugadores: de cada partida, su
título, su héroe y dónde está.
"""
import re
from datetime import timedelta

from django.conf import settings
from django.db.models import Avg, Count, Max, Q
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import gettext as _

from game.limits import MAX_NARRATION_ATTEMPTS
from game.models import AIInvocation, Campaign, ModelSlot, Turn
from game.services import get_game_master, service_rejections, state_error

from ..access import can, taller_view

RECENT = timedelta(hours=24)
SHOWN_CAMPAIGNS = 20
SHOWN_ERRORS = 5
SHOWN_PENDING = 20
CHECK_TIMEOUT = 3  # segundos: la página no espera más a Ollama

# Una dirección o una IP dentro de un error: no se enseña.
_ADDRESS = re.compile(r'https?://\S+|\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b')


def masked(text: str) -> str:
    return _ADDRESS.sub('…', text)


def _service():
    """Cómo está el Maestro de Juego ahora: (estado, problema en palabras, comprobación)."""
    gm = get_game_master()
    if not hasattr(gm, 'check'):  # el falso: no hay servicio que comprobar
        return {'fake': True, 'level': 'ok', 'check': None, 'problem': ''}
    check = gm.check(timeout=CHECK_TIMEOUT)
    problems = {
        'unreachable': _('No responde: está apagado, la red falla o tarda más de %(s)s s.') % {'s': CHECK_TIMEOUT},
        'http': _('Responde con un error HTTP %(status)s. Si usa clave (OLLAMA_API_KEY), revísala.')
        % {'status': check.http_status},
        'bad_response': _('Responde, pero no como Ollama: revisa la dirección configurada.'),
        'model_missing': _('Responde, pero no tiene el modelo «%(model)s»: instálalo con «ollama pull %(model)s» '
                           'o cambia OLLAMA_MODEL.') % {'model': gm.model},
    }
    if check.problem:
        level = 'error'
    elif not check.model_loaded:
        level = 'warn'  # se carga con la primera llamada: esa tarda más
    else:
        level = 'ok'
    return {'fake': False, 'level': level, 'check': check, 'problem': problems.get(check.problem, ''),
            'model': gm.model}


def _calls(since):
    """Las llamadas al modelo desde `since`: por tipo, por versión de prompt y los últimos fallos."""
    calls = AIInvocation.objects.filter(created_at__gte=since)
    kinds = {row['kind']: row for row in calls.values('kind').annotate(
        n=Count('pk'), failed=Count('pk', filter=Q(ok=False)), avg=Avg('duration_ms'), top=Max('duration_ms'))}
    labels = {'interpret': _('Interpretar'), 'narrate': _('Narrar')}
    rows = [dict(kinds[kind], label=labels.get(kind, kind)) for kind in ('interpret', 'narrate') if kind in kinds]
    rows += [dict(row, label=kind) for kind, row in kinds.items() if kind not in labels]
    versions = calls.values('prompt_version', 'model').annotate(n=Count('pk')).order_by('-n', 'prompt_version')
    errors = [(call.created_at, labels.get(call.kind, call.kind), masked(call.error))
              for call in calls.filter(ok=False).order_by('-pk')[:SHOWN_ERRORS]]
    return {'rows': rows, 'total': sum(row['n'] for row in rows), 'versions': list(versions), 'errors': errors}


def _campaigns(since):
    """Las partidas con alguna acción desde `since`, la más reciente primero."""
    active = (Campaign.objects.annotate(last=Max('turns__created_at'),
                                        recent=Count('turns', filter=Q(turns__created_at__gte=since)))
              .filter(last__gte=since).select_related('hero', 'place').order_by('-last'))
    shown = list(active[:SHOWN_CAMPAIGNS])
    return {'shown': [(campaign, state_error(campaign) is not None) for campaign in shown],
            'count': active.count(), 'total': Campaign.objects.count()}


def _pending():
    turns = Turn.objects.filter(status=Turn.Status.PENDING_NARRATION).select_related('campaign').order_by('-pk')
    shown = list(turns[:SHOWN_PENDING])
    states = {'failed': 0, 'running': 0, 'queued': 0}
    for turn in turns:
        states[turn.narration_state] += 1
    return {'shown': shown, 'count': sum(states.values()), 'states': states, 'max_attempts': MAX_NARRATION_ATTEMPTS}


@taller_view('game.view_campaign')
def game_status(request):
    now = timezone.now()
    since = now - RECENT
    context = {
        'section': 'game', 'service': _service(), 'campaigns': _campaigns(since),
        'slots': {'busy': ModelSlot.objects.filter(until__gt=now).count(), 'max': settings.OLLAMA_MAX_CONCURRENT,
                  'per_player': settings.OLLAMA_MAX_PER_PLAYER, 'timeout': settings.OLLAMA_TIMEOUT},
    }
    if can(request.user, 'game.view_aiinvocation'):
        context['calls'] = _calls(since)
    if can(request.user, 'game.view_turn'):
        context['pending'] = _pending()
        context['rejections'] = service_rejections(since)
    return render(request, 'taller/game.html', context)
