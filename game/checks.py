"""Comprobaciones de configuración del Maestro de Juego (`manage.py check`)."""
from urllib.parse import urlsplit

from django.conf import settings
from django.core import checks

LOOPBACK = {'localhost', '127.0.0.1', '::1'}


@checks.register()
def game_master_settings(app_configs, **kwargs):
    errors = []
    timeout = settings.OLLAMA_TIMEOUT
    wait = settings.OLLAMA_QUEUE_WAIT
    if timeout <= 0:
        errors.append(checks.Error('OLLAMA_TIMEOUT debe ser mayor que 0.', id='game.E001'))
    if settings.OLLAMA_MAX_CONCURRENT < 1:
        errors.append(checks.Error('OLLAMA_MAX_CONCURRENT debe ser al menos 1.', id='game.E002'))
    if wait < 0:
        errors.append(checks.Error('OLLAMA_QUEUE_WAIT no puede ser negativo.', id='game.E003'))
    if settings.OLLAMA_MAX_PER_PLAYER < 0:
        errors.append(checks.Error('OLLAMA_MAX_PER_PLAYER no puede ser negativo (0 = sin tope).', id='game.E006'))
    limits = (settings.GAME_TURNS_PER_MINUTE, settings.GAME_TURNS_PER_DAY, settings.GAME_ACTIONS_PER_MINUTE,
              settings.GAME_ACTIONS_PER_DAY, settings.GAME_CAMPAIGNS_PER_DAY)
    if any(limit < 0 for limit in limits):
        errors.append(checks.Error('Los límites de acciones no pueden ser negativos (0 = sin límite).',
                                   id='game.E004'))

    from .services import STUCK_AFTER  # import tardío: services importa modelos
    if timeout + wait >= STUCK_AFTER.total_seconds():
        errors.append(checks.Error(
            'OLLAMA_TIMEOUT + OLLAMA_QUEUE_WAIT debe ser menor que el tiempo tras el que un turno se da '
            f'por interrumpido ({int(STUCK_AFTER.total_seconds())} s).',
            hint='Baja OLLAMA_TIMEOUT u OLLAMA_QUEUE_WAIT.', id='game.E005',
        ))

    url = urlsplit(settings.OLLAMA_BASE_URL)
    uses_ollama = settings.GAME_MASTER.endswith('OllamaGameMaster')
    if uses_ollama and not settings.DEBUG and url.scheme == 'http' and url.hostname not in LOOPBACK:
        errors.append(checks.Warning(
            'La conexión con Ollama va por HTTP sin cifrar a otra máquina, y Ollama no tiene autenticación: '
            'cualquiera que alcance ese puerto puede usar el modelo.',
            hint='Limita el puerto con el cortafuegos a este servidor o pon Ollama detrás de un proxy con '
                 'HTTPS y autenticación (OLLAMA_BASE_URL=https://…, OLLAMA_API_KEY). Ver docs/operacion.md §4.',
            id='game.W001',
        ))
    if settings.OLLAMA_API_KEY and url.scheme == 'http' and url.hostname not in LOOPBACK:
        errors.append(checks.Warning(
            'OLLAMA_API_KEY viaja sin cifrar por HTTP.',
            hint='Usa una URL https:// para OLLAMA_BASE_URL.', id='game.W002',
        ))
    return errors
