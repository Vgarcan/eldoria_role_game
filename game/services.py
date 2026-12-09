"""Servicio de partida y turnos (capa de aplicación).

Flujo (README §7): reclamar la petición → interpretar SIN bloqueos → transacción corta con
la partida bloqueada (revisión vigente, motor, efectos, evento, revisión+1) → narrar tras el
commit. Un fallo del Maestro de Juego nunca revierte ni repite efectos ya confirmados.
"""
from __future__ import annotations

import logging
import uuid

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import translation
from django.utils.module_loading import import_string
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from engine.actions import STABILIZE, ActionError, Intent, resolve_intent, validate_intent
from engine.bestiary import MONSTERS
from engine.catalog import SKILLS
from engine.dice import DiceRoller, RandomDice
from narrator.base import InterpretContext, NarrationContext, VisibleFoe

from .models import AIInvocation, Campaign, Foe, Hero, Turn

logger = logging.getLogger(__name__)

MAX_TEXT_LEN = 500
FALLBACK_CLARIFICATION = gettext_lazy('No he entendido bien la acción. ¿Puedes reformularla?')
STALE_REASON = gettext_lazy('El estado de la partida cambió mientras actuabas. Vuelve a intentarlo.')

# Motivos de rechazo del motor (ActionError.code), con sus datos como %(nombre)s.
ACTION_ERROR_TEXTS = {
    'rest_with_foes': gettext_lazy('No puedes descansar con enemigos cerca.'),
    'already_rested': gettext_lazy('%(hero)s ya está completamente descansado.'),
    'hero_dead': gettext_lazy('%(hero)s ha muerto.'),
    'hero_down': gettext_lazy('%(hero)s está inconsciente y moribundo: solo puede intentar estabilizarse.'),
    'not_down': gettext_lazy('%(hero)s no está moribundo.'),
    'no_target': gettext_lazy('No hay ningún objetivo «%(target)s» a la vista.'),
}


def campaign_language(campaign: Campaign) -> str:
    """Idioma en que se juega: el del perfil del jugador (lo cambia en sus ajustes).

    Lo que se escribe a partir de ahora (narración, aclaraciones, rechazos) sale en ese idioma,
    escriba el jugador en el que escriba. Lo ya escrito no se traduce.
    """
    language = campaign.owner.language
    return language if language in dict(settings.LANGUAGES) else settings.LANGUAGE_CODE


def in_language(campaign: Campaign, text) -> str:
    """Texto que se guarda en la partida, en el idioma del jugador."""
    with translation.override(campaign_language(campaign)):
        return str(text)


def localized(campaign: Campaign, name: str) -> str:
    """Nombre del catálogo (enemigo, habilidad…) en el idioma del jugador."""
    with translation.override(campaign_language(campaign)):
        return translation.gettext(name)


def _localized_events(campaign: Campaign, events) -> tuple[dict, ...]:
    """Eventos con los nombres de enemigos traducidos (el del héroe no se toca)."""
    hero_name = campaign.hero.name
    result = []
    for event in events:
        event = dict(event)
        for key in ('attacker', 'target'):
            if key in event and event[key] != hero_name:
                event[key] = localized(campaign, event[key])
        result.append(event)
    return tuple(result)


def action_error_text(campaign: Campaign, error: ActionError) -> str:
    template = ACTION_ERROR_TEXTS.get(error.code)
    if template is None:  # código nuevo sin traducir: mejor el mensaje del motor que nada
        return str(error)
    return in_language(campaign, template) % error.params


class TurnError(Exception):
    """Petición inválida (texto vacío o demasiado largo)."""


class TurnConflict(Exception):
    """Se reutilizó un identificador de petición con un contenido distinto."""


def get_game_master():
    return import_string(settings.GAME_MASTER)()


def _interpret_context(campaign: Campaign) -> InterpretContext:
    foes = tuple(VisibleFoe(f.ref, localized(campaign, f.name))
                 for f in campaign.foes.filter(active=True).order_by('id'))
    skills = tuple((key, localized(campaign, skill.name)) for key, skill in SKILLS.items())
    return InterpretContext(hero_name=campaign.hero.name, foes=foes, skills=skills, language=campaign_language(campaign))


def _claim(campaign: Campaign, request_id: uuid.UUID, text: str, expected_revision: int):
    """Registra la petición. Devuelve (turno, creado). Una carrera duplicada no crea dos."""
    try:
        with transaction.atomic():
            turn = Turn.objects.create(
                campaign=campaign, request_id=request_id, player_text=text,
                revision_seen=expected_revision,
            )
        return turn, True
    except IntegrityError:
        return Turn.objects.get(campaign=campaign, request_id=request_id), False


def _record_call(turn: Turn, gm) -> None:
    """Guarda la traza de la última llamada del Maestro de Juego, si el adaptador la ofrece."""
    call = getattr(gm, 'last_call', None)
    if call is None:
        return
    gm.last_call = None
    AIInvocation.objects.create(
        campaign_id=turn.campaign_id, turn=turn, kind=call.kind, model=call.model,
        prompt_version=call.prompt_version, duration_ms=call.duration_ms, ok=call.ok, error=call.error,
    )


def _reject(turn: Turn, reason: str, intent: Intent | None = None) -> Turn:
    turn.status = Turn.Status.REJECTED
    turn.rejection_reason = reason[:200]
    if intent:
        turn.intent = intent.as_dict()
    turn.save()
    return turn


def _resolve(turn: Turn, intent: Intent, dice: DiceRoller) -> Turn:
    """Transacción corta: bloquea la partida y aplica el resultado una sola vez."""
    with transaction.atomic():
        campaign = Campaign.objects.select_for_update().get(pk=turn.campaign_id)
        turn = Turn.objects.select_for_update().get(pk=turn.pk)
        if turn.status != Turn.Status.RECEIVED:  # otro proceso ya lo resolvió
            return turn
        if campaign.revision != turn.revision_seen:
            return _reject(turn, in_language(campaign, STALE_REASON), intent)

        hero = campaign.hero
        foes = list(campaign.foes.select_for_update().filter(active=True).order_by('id'))
        try:
            outcome = resolve_intent(dice, hero.to_state(), [f.to_state() for f in foes], intent)
        except ActionError as error:
            return _reject(turn, action_error_text(campaign, error), intent)

        if outcome.state_changed:
            hero.level, hero.xp = outcome.hero.level, outcome.hero.xp
            hero.hp, hero.max_hp = max(outcome.hero.hp, -10), outcome.hero.max_hp  # -10 = muerte
            if outcome.mp is not None:
                hero.mp = outcome.mp
            hero.skill_points += sum(lu.skill_points for lu in outcome.level_ups)
            hero.attribute_points += sum(lu.attribute_points for lu in outcome.level_ups)
            hero.save()
            after = {f.ref: f.combatant for f in outcome.foes}
            for foe in foes:
                foe.hp = after[foe.ref].hp
                foe.active = foe.ref not in outcome.defeated
                foe.save(update_fields=['hp', 'active'])
            campaign.revision += 1
            campaign.save(update_fields=['revision', 'updated_at'])

        turn.intent = intent.as_dict()
        turn.events = list(outcome.events)
        turn.revision_after = campaign.revision
        turn.status = Turn.Status.PENDING_NARRATION
        turn.save()
        return turn


def narrate_turn(turn: Turn, gm=None) -> Turn:
    """Genera la narración de un turno resuelto. Si falla, queda pendiente (se puede reintentar)."""
    if turn.status != Turn.Status.PENDING_NARRATION:
        return turn
    # Una aclaración es la pregunta tal cual: pasarla por el modelo solo puede inventar hechos.
    if (turn.intent or {}).get('action') == 'clarify':
        turn.narration = turn.intent['clarification']
        turn.status = Turn.Status.COMPLETE
        turn.save(update_fields=['narration', 'status', 'updated_at'])
        return turn
    gm = gm or get_game_master()
    context = NarrationContext(
        hero_name=turn.campaign.hero.name, player_text=turn.player_text,
        intent=turn.intent or {}, events=_localized_events(turn.campaign, turn.events),
        language=campaign_language(turn.campaign),
    )
    try:
        text = gm.narrate(context)
    except Exception:  # noqa: BLE001 - el narrador es un adaptador externo
        logger.exception('Fallo al narrar el turno %s; queda pendiente', turn.pk)
        _record_call(turn, gm)
        return turn
    _record_call(turn, gm)
    turn.narration = text
    turn.status = Turn.Status.COMPLETE
    turn.save(update_fields=['narration', 'status', 'updated_at'])
    return turn


def submit_turn(
    campaign: Campaign, *, request_id: uuid.UUID, text: str, expected_revision: int,
    gm=None, dice: DiceRoller | None = None,
) -> Turn:
    """Procesa una acción de texto libre del jugador. La autorización de la partida es previa."""
    text = (text or '').strip()
    if not text:
        raise TurnError(_('Escribe qué quieres hacer.'))
    if len(text) > MAX_TEXT_LEN:
        raise TurnError(_('La acción no puede superar %(max)d caracteres.') % {'max': MAX_TEXT_LEN})
    gm = gm or get_game_master()
    dice = dice or RandomDice()

    turn, created = _claim(campaign, request_id, text, expected_revision)
    if not created:
        if turn.player_text != text:
            raise TurnConflict(_('Este identificador de petición ya se usó con otra acción.'))
        return turn  # reenvío idempotente: no se repiten efectos

    # Se lee el estado fresco de la BD (la instancia recibida puede estar en caché).
    if Hero.objects.filter(campaign=campaign, hp__lte=0, hp__gt=-10).exists():
        # Héroe moribundo: la única acción posible es intentar estabilizarse; no se interpreta
        # el texto (ni se gasta una llamada al modelo).
        intent = Intent(STABILIZE)
    else:
        # Interpretación sin bloqueos de BD. Cualquier fallo del modelo o intención inválida
        # se convierte en una aclaración sin efectos.
        try:
            intent = validate_intent(gm.interpret(_interpret_context(campaign), text))
        except Exception:  # noqa: BLE001 - IntentError o fallo del adaptador
            logger.warning('Intención inválida o error del intérprete en el turno %s', turn.pk, exc_info=True)
            intent = Intent('clarify', clarification=in_language(campaign, FALLBACK_CLARIFICATION))
        _record_call(turn, gm)

    turn = _resolve(turn, intent, dice)
    return narrate_turn(turn, gm)


def spawn_foe(campaign: Campaign, monster_key: str) -> Foe:
    """Añade un enemigo a la escena (cambia el estado: sube la revisión)."""
    if monster_key not in MONSTERS:
        raise ValueError(f'Monstruo desconocido: {monster_key!r}')
    monster = MONSTERS[monster_key]
    with transaction.atomic():
        locked = Campaign.objects.select_for_update().get(pk=campaign.pk)
        number = locked.foes.filter(monster=monster_key).count() + 1
        foe = Foe.objects.create(
            campaign=locked, ref=f'{monster_key}_{number}', monster=monster_key, name=monster.name,
            hp=monster.hp, max_hp=monster.hp, armor_class=monster.armor_class,
            attack_bonus=monster.attack_bonus, damage=str(monster.damage),
            xp_reward=monster.xp_reward,
        )
        locked.revision += 1
        locked.save(update_fields=['revision', 'updated_at'])
    campaign.revision = locked.revision
    return foe
