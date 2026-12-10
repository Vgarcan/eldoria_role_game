"""Servicio de partida y turnos (capa de aplicación).

Flujo (README §7): límite de acciones del jugador → reclamar la petición → comprobar sin
gastar modelo (revisión, muerte, otro turno en curso, datos que el motor admite) → interpretar
SIN bloqueos → transacción
corta con la partida bloqueada (revisión vigente, motor, efectos, evento, revisión+1) → narrar
tras el commit, en la misma petición o en otra que pide la página. Un fallo del Maestro de
Juego nunca revierte ni repite efectos ya confirmados, y ningún turno se queda atascado: o se
resuelve, o se rechaza sin efectos, o queda con la narración por reintentar.

Las acciones de los botones (moverse, comerciar, equiparse: `submit_action`) siguen el mismo
camino sin el Maestro de Juego: la intención ya viene construida y el resultado se cuenta con
los hechos confirmados y el texto del lugar.
"""
from __future__ import annotations

import logging
import re
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone, translation
from django.utils.module_loading import import_string
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from engine.actions import (
    STABILIZE,
    WORLD_ACTIONS,
    EngineError,
    Intent,
    IntentError,
    check_state,
    resolve_intent,
    validate_intent,
)
from engine.bestiary import MONSTERS
from engine.catalog import SKILLS
from engine.dice import DiceRoller, RandomDice
from engine.state import HERO_DIES_AT
from narrator.base import GameMasterUnavailable, InterpretContext, NarrationContext, SceneContext, VisibleFoe
from narrator.facts import event_lines, money_text
from narrator.fake import FakeGameMaster
from world.models import Place

from .limits import MAX_NARRATION_ATTEMPTS, ModelBusy, model_slot, turn_limit_reason
from .models import AIInvocation, Campaign, Foe, Hero, Turn, narration_lease
from .world_state import apply_world_outcome, item_names, place_names, surroundings

logger = logging.getLogger(__name__)

MAX_TEXT_LEN = 500
RECENT_TURNS = 3  # turnos anteriores que ven el intérprete y el narrador (para dar continuidad)
# Un turno que sigue «recibido» pasado este tiempo se da por interrumpido (proceso caído, etc.).
# Debe superar el tiempo máximo de interpretar (OLLAMA_TIMEOUT).
STUCK_AFTER = timedelta(minutes=5)

FALLBACK_CLARIFICATION = gettext_lazy('No he entendido bien la acción. ¿Puedes reformularla?')
STALE_REASON = gettext_lazy('El estado de la partida cambió mientras actuabas. Vuelve a intentarlo.')
GM_UNAVAILABLE = gettext_lazy('El Maestro de Juego no está disponible ahora mismo. Tu acción no ha tenido '
                              'efecto: inténtalo de nuevo en un momento.')
BUSY_REASON = gettext_lazy('Ya hay una acción en curso en esta partida. Espera a que termine.')
GM_BUSY = gettext_lazy('El Maestro de Juego está atendiendo otras partidas. Tu acción no ha tenido '
                       'efecto: inténtalo de nuevo en un momento.')
PLAYER_BUSY = gettext_lazy('El Maestro de Juego aún está con tu acción anterior. Esta no ha tenido efecto: '
                           'inténtala de nuevo en un momento.')
WHICH_FOE = gettext_lazy('¿A cuál atacas? Di su número, por ejemplo «%(example)s».')
INTERRUPTED_REASON = gettext_lazy('La acción se interrumpió antes de resolverse y no ha tenido efecto.')
INTERNAL_ERROR = gettext_lazy('Algo falló al resolver tu acción y no ha tenido ningún efecto. '
                              'Inténtalo de nuevo.')
BROKEN_STATE = gettext_lazy('Los datos de esta partida no son válidos y no se puede jugar hasta que los '
                            'corrijan. Avisa al administrador.')

# Motivos de rechazo del motor (ActionError.code), con sus datos como %(nombre)s.
ACTION_ERROR_TEXTS = {
    'rest_with_foes': gettext_lazy('No puedes descansar con enemigos cerca.'),
    'already_rested': gettext_lazy('%(hero)s ya está completamente descansado.'),
    'hero_dead': gettext_lazy('%(hero)s ha muerto.'),
    'hero_down': gettext_lazy('%(hero)s está inconsciente y moribundo: solo puede intentar estabilizarse.'),
    'not_down': gettext_lazy('%(hero)s no está moribundo.'),
    'no_target': gettext_lazy('No hay ningún objetivo «%(target)s» a la vista.'),
    'target_down': gettext_lazy('%(target)s ya está fuera de combate.'),
    'no_combat': gettext_lazy('No hay ningún combate del que huir.'),
    'unknown_action': gettext_lazy('Esa acción todavía no se puede hacer en el juego.'),
    'foes_near': gettext_lazy('No puedes hacer eso con enemigos cerca.'),
    'no_exit': gettext_lazy('Desde aquí no se puede ir a %(place)s.'),
    'not_for_sale': gettext_lazy('Aquí no venden %(item)s.'),
    'out_of_stock': gettext_lazy('Solo quedan %(stock)s de %(item)s.'),
    'not_enough_money': gettext_lazy('No te llega el dinero: cuesta %(cost)s y llevas %(money)s.'),
    'no_buyer': gettext_lazy('Aquí nadie compra objetos.'),
    'not_carried': gettext_lazy('No llevas %(item)s.'),
    'not_enough_items': gettext_lazy('Solo llevas %(quantity)s de %(item)s.'),
    'sell_equipped': gettext_lazy('Quítate %(item)s antes de venderlo.'),
    'not_equippable': gettext_lazy('%(item)s no es algo que se pueda llevar puesto.'),
    'already_equipped': gettext_lazy('Ya llevas puesto %(item)s.'),
    'class_cannot_use': gettext_lazy('Tu clase (%(hero_class)s) no puede llevar %(item)s.'),
    'two_handed_shield': gettext_lazy('Un arma a dos manos no se combina con escudo: quítate antes el escudo.'),
    'shield_two_handed': gettext_lazy('Con un arma a dos manos no te queda mano para el escudo: '
                                      'quítate antes el arma.'),
    'not_equipped': gettext_lazy('No llevas puesto %(item)s.'),
    'invalid_state': BROKEN_STATE,  # StateError: datos de la partida que el reglamento no admite
}

# Lo que aparece como acción del jugador al pulsar un botón de la partida.
ACTION_LABELS = {
    'move': gettext_lazy('Ir a %(place)s'),
    'buy': gettext_lazy('Comprar %(item)s%(times)s'),
    'sell': gettext_lazy('Vender %(item)s%(times)s'),
    'equip': gettext_lazy('Equipar %(item)s'),
    'unequip': gettext_lazy('Quitarse %(item)s'),
}
ACTION_NOT_ALLOWED = gettext_lazy('Esa acción no se puede pedir desde un botón.')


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


def foe_label(campaign: Campaign, name: str, ref: str | None) -> str:
    """Nombre de un enemigo en el idioma del jugador, con su número si lo tiene: «Lobo 2»."""
    label = localized(campaign, name)
    suffix = (ref or '').rpartition('_')[2]
    return f'{label} {suffix}' if suffix.isdigit() else label


def _localized_events(campaign: Campaign, events) -> tuple[dict, ...]:
    """Eventos con los nombres de enemigos traducidos y numerados (el del héroe no se toca), y los
    de lugares y objetos en el idioma del jugador (`place_name`, `item_name`)."""
    hero_name = campaign.hero.name
    language = campaign_language(campaign)
    places = place_names((e['place'] for e in events if 'place' in e), language)
    items = item_names((e['item'] for e in events if 'item' in e), language)
    result = []
    for event in events:
        event = dict(event)
        if 'place' in event:
            event['place_name'] = places.get(event['place'], event['place'])
        if 'item' in event:
            event['item_name'] = items.get(event['item'], event['item'])
        for key in ('attacker', 'target'):
            if key in event and event[key] != hero_name:
                event[key] = foe_label(campaign, event[key], event.get(f'{key}_ref', event.get('ref')))
        if event.get('type') == 'initiative':
            event['order'] = [dict(actor, name=foe_label(campaign, actor['name'], actor['ref']))
                              if actor.get('ref') else actor for actor in event['order']]
        result.append(event)
    return tuple(result)


def action_error_text(campaign: Campaign, error: EngineError) -> str:
    template = ACTION_ERROR_TEXTS.get(getattr(error, 'code', ''))
    if template is None:  # código nuevo sin traducir: mejor el mensaje del motor que nada
        return str(error)
    params = dict(error.params)
    language = campaign_language(campaign)
    if 'target' in params:  # nombre del bestiario: en el idioma del jugador
        params['target'] = localized(campaign, params['target'])
    if 'hero_class' in params:
        params['hero_class'] = localized(campaign, params['hero_class']).lower()
    if 'item' in params:
        params['item'] = item_names([params['item']], language).get(params['item'], params['item'])
    if 'place' in params:
        params['place'] = place_names([params['place']], language).get(params['place'], params['place'])
    for key in ('cost', 'money'):
        if key in params:
            params[key] = money_text(params[key], language)
    return in_language(campaign, template) % params


class TurnError(Exception):
    """Petición inválida (texto vacío o demasiado largo)."""


class TurnConflict(Exception):
    """Se reutilizó un identificador de petición con un contenido distinto."""


def get_game_master():
    return import_string(settings.GAME_MASTER)()


def _last_turns(campaign: Campaign, before: Turn | None = None, *, written: bool = False) -> list[Turn]:
    """Los últimos turnos ya contados de la partida (antes de `before`), del más antiguo al más
    reciente. `written`: solo los que escribió el jugador, no los de los botones."""
    turns = campaign.turns.filter(status=Turn.Status.COMPLETE)
    if before is not None:
        turns = turns.filter(pk__lt=before.pk)
    if written:
        turns = turns.filter(source=Turn.Source.TEXT)
    return list(turns.order_by('-pk')[:RECENT_TURNS])[::-1]


def _interpret_context(campaign: Campaign) -> InterpretContext:
    # Con el mismo número que ve el jugador («lobo_2 (Lobo 2)»): «ataco al lobo 2» casa sin adivinar.
    foes = tuple(VisibleFoe(f.ref, foe_label(campaign, f.name, f.ref))
                 for f in campaign.foes.filter(active=True).order_by('id'))
    skills = tuple((key, localized(campaign, skill.name)) for key, skill in SKILLS.items())
    # Lo que escribió antes y la acción que salió: para entender «otra vez» o «al segundo».
    recent = tuple((t.player_text, t.intent) for t in _last_turns(campaign, written=True) if t.intent)
    return InterpretContext(hero_name=campaign.hero.name, foes=foes, skills=skills,
                            language=campaign_language(campaign), recent=recent)


def _scene(campaign: Campaign, before: Turn | None = None) -> SceneContext:
    """Lo que el héroe tiene delante, para el narrador: el lugar tal como lo escribió el autor del
    mundo, adónde se puede ir, los comerciantes, los enemigos a la vista y los últimos turnos
    contados. Nada que no esté en el mundo o en la partida."""
    language = campaign_language(campaign)
    foes = tuple(foe_label(campaign, f.name, f.ref) for f in campaign.foes.filter(active=True).order_by('id'))
    recent = tuple((t.player_text, t.narration) for t in _last_turns(campaign, before) if t.narration)
    place = campaign.place
    if place is None:  # partida de antes de que hubiera mundo: sin lugar que contar
        return SceneContext(foes=foes, recent=recent)
    return SceneContext(
        place=place.name_in(language),
        inside=place.parent.name_in(language) if place.parent_id else '',
        description=place.description_in(language),
        exits=tuple(there.name_in(language) for there, _minutes in place.exits()),
        shops=tuple(shop.name_in(language) for shop in place.shops.all()),
        foes=foes, recent=recent,
    )


def _claim(campaign: Campaign, request_id: uuid.UUID, text: str, expected_revision: int,
           source: str = Turn.Source.TEXT):
    """Registra la petición. Devuelve (turno, creado). Una carrera duplicada no crea dos."""
    try:
        with transaction.atomic():
            turn = Turn.objects.create(
                campaign=campaign, request_id=request_id, player_text=text,
                revision_seen=expected_revision, source=source,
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

        # El héroe también se bloquea: un reparto de habilidades simultáneo espera a este turno. Su
        # inventario solo cambia aquí, con el héroe bloqueado.
        hero = Hero.objects.select_for_update().get(campaign=campaign)
        inventory = {row.item.slug: row for row in hero.items.select_related('item')}
        foes = list(campaign.foes.select_for_update().filter(active=True).order_by('id'))
        try:
            outcome = resolve_intent(dice, hero.to_state(inventory.values()), [f.to_state() for f in foes], intent,
                                     world=surroundings(campaign, intent))
        except EngineError as error:
            return _reject(turn, action_error_text(campaign, error), intent)

        if outcome.state_changed:
            hero.level, hero.xp = outcome.hero.level, outcome.hero.xp
            hero.hp, hero.max_hp = outcome.hero.hp, outcome.hero.max_hp  # el motor ya limita a la muerte
            hero.initiative = outcome.hero_initiative
            changed = ['level', 'xp', 'hp', 'max_hp', 'initiative']
            if outcome.max_mp is not None:
                hero.max_mp = outcome.max_mp
                changed.append('max_mp')
            if outcome.mp is not None:
                hero.mp = outcome.mp
                changed.append('mp')
            if outcome.level_ups:
                hero.skill_points += sum(lu.skill_points for lu in outcome.level_ups)
                hero.attribute_points += sum(lu.attribute_points for lu in outcome.level_ups)
                changed += ['skill_points', 'attribute_points']
            changed += apply_world_outcome(campaign, hero, inventory, outcome, intent)
            hero.save(update_fields=changed)  # solo lo que cambia: no pisa las habilidades
            after = {f.ref: f for f in outcome.foes}
            for foe in foes:
                foe.hp = after[foe.ref].combatant.hp
                # Derrotados y los que se quedan atrás al huir salen de la escena.
                foe.active = foe.ref not in outcome.defeated and foe.ref not in outcome.fled
                in_combat = foe.active and outcome.hero_initiative is not None
                foe.initiative = after[foe.ref].initiative if in_combat else None
                foe.save(update_fields=['hp', 'active', 'initiative'])
            campaign.revision += 1
            campaign.elapsed_seconds += outcome.elapsed_seconds
            campaign.save(update_fields=['revision', 'elapsed_seconds', 'place', 'updated_at'])

        turn.intent = intent.as_dict()
        turn.events = list(outcome.events)
        turn.revision_after = campaign.revision
        turn.status = Turn.Status.PENDING_NARRATION
        turn.save()
        return turn


def narrate_turn(turn: Turn, gm=None) -> Turn:
    """Genera la narración de un turno resuelto. Si falla, queda pendiente (se puede reintentar).

    Antes de llamar al modelo se reserva el turno (`narration_started_at`) con una sola
    sentencia: si dos pestañas lo piden a la vez, solo una llama al modelo y la otra devuelve
    el turno tal como está. Una reserva caducada (proceso caído) se puede volver a coger.
    """
    if turn.status != Turn.Status.PENDING_NARRATION:
        return turn
    # Una aclaración es la pregunta tal cual: pasarla por el modelo solo puede inventar hechos.
    if (turn.intent or {}).get('action') == 'clarify':
        turn.narration = turn.intent['clarification']
        turn.status = Turn.Status.COMPLETE
        turn.save(update_fields=['narration', 'status', 'updated_at'])
        return turn

    started = timezone.now()
    mine = Turn.objects.filter(pk=turn.pk, status=Turn.Status.PENDING_NARRATION)
    free = Q(narration_started_at__isnull=True) | Q(narration_started_at__lt=started - narration_lease())
    if not mine.filter(free).update(narration_started_at=started):
        turn.refresh_from_db()  # otra petición la está narrando (o ya terminó)
        return turn
    mine = mine.filter(narration_started_at=started)  # mientras la reserva siga siendo nuestra

    gm = gm or get_game_master()
    if turn.narration_attempts >= MAX_NARRATION_ATTEMPTS:
        gm = FakeGameMaster()  # B7: tras tantos fallos, los hechos tal cual, sin volver a llamar al modelo
    context = NarrationContext(
        hero_name=turn.campaign.hero.name, player_text=turn.player_text,
        intent=turn.intent or {}, events=_localized_events(turn.campaign, turn.events),
        language=campaign_language(turn.campaign), scene=_scene(turn.campaign, before=turn),
    )
    try:
        with model_slot(gm, turn.campaign.owner_id):
            text = gm.narrate(context)
    except Exception as error:  # noqa: BLE001 - el narrador es un adaptador externo
        if isinstance(error, ModelBusy):
            logger.warning('Sin plaza para narrar el turno %s; queda pendiente', turn.pk)
        else:
            logger.exception('Fallo al narrar el turno %s; queda pendiente', turn.pk)
        _record_call(turn, gm)
        mine.update(narration_started_at=None, narration_attempts=F('narration_attempts') + 1,
                    updated_at=timezone.now())
        turn.refresh_from_db()
        return turn
    _record_call(turn, gm)
    mine.update(narration=text, status=Turn.Status.COMPLETE, narration_started_at=None, updated_at=timezone.now())
    turn.refresh_from_db()
    return turn


def expire_stuck_turns(campaign: Campaign) -> int:
    """Rechaza (sin efectos) los turnos que llevan demasiado tiempo «recibidos».

    Solo puede pasar si el proceso murió a mitad de turno: lo resuelto siempre sale de
    «recibido» en la misma transacción que aplica los efectos.
    """
    return (Turn.objects
            .filter(campaign=campaign, status=Turn.Status.RECEIVED, created_at__lt=timezone.now() - STUCK_AFTER)
            .update(status=Turn.Status.REJECTED, rejection_reason=in_language(campaign, INTERRUPTED_REASON),
                    updated_at=timezone.now()))


def _precheck(turn: Turn, campaign: Campaign) -> str | None:
    """Motivo para rechazar el turno antes de gastar una llamada al modelo (o None)."""
    expire_stuck_turns(campaign)
    if Campaign.objects.filter(pk=campaign.pk).values_list('revision', flat=True).get() != turn.revision_seen:
        return in_language(campaign, STALE_REASON)
    if Hero.objects.filter(campaign=campaign, hp__lte=HERO_DIES_AT).exists():
        return in_language(campaign, ACTION_ERROR_TEXTS['hero_dead']) % {'hero': campaign.hero.name}
    if Turn.objects.filter(campaign=campaign, status=Turn.Status.RECEIVED).exclude(pk=turn.pk).exists():
        return in_language(campaign, BUSY_REASON)
    if _state_is_broken(campaign):
        return in_language(campaign, BROKEN_STATE)
    return None


def state_error(campaign: Campaign) -> Exception | None:
    """El motivo por el que el motor no acepta los datos de la partida (E1, E3), o None si los
    acepta. Solo pasa si se tocaron sin el admin. Lo usan las comprobaciones previas de cada turno
    y la parte «Juego» del taller."""
    try:
        hero = Hero.objects.get(campaign=campaign)
        check_state(hero.to_state(), [f.to_state() for f in campaign.foes.filter(active=True)])
    except (ValueError, TypeError, Hero.DoesNotExist) as error:  # EngineError y DiceError son ValueError
        return error
    return None


def _state_is_broken(campaign: Campaign) -> bool:
    """¿Tiene la partida datos que el motor no acepta? Mejor decirlo antes de gastar una llamada al
    modelo que fallar a mitad del turno."""
    error = state_error(campaign)
    if error is not None:
        logger.error('La partida %s tiene datos que el motor no acepta', campaign.pk, exc_info=error)
        return True
    return False


# Rechazos que no son culpa del jugador sino del servicio (parte «Juego» del taller): el texto se
# guarda en el idioma del jugador, así que se buscan todos sus idiomas. Si un texto cambia, los
# turnos anteriores con el texto viejo ya no cuentan.
SERVICE_REJECTIONS = {
    'unavailable': (GM_UNAVAILABLE,),
    'busy': (GM_BUSY, PLAYER_BUSY),
    'internal': (INTERNAL_ERROR, INTERRUPTED_REASON),
}


def service_rejections(since) -> dict[str, int]:
    """Cuántos turnos se rechazaron desde `since` por cada motivo de `SERVICE_REJECTIONS`."""
    counts = {}
    rejected = Turn.objects.filter(status=Turn.Status.REJECTED, created_at__gte=since)
    for code, texts in SERVICE_REJECTIONS.items():
        variants = set()
        for language, _name in settings.LANGUAGES:
            with translation.override(language):
                variants |= {str(text)[:200] for text in texts}
        counts[code] = rejected.filter(rejection_reason__in=variants).count()
    return counts


def _interpret(turn: Turn, campaign: Campaign, gm, text: str) -> Intent | str:
    """Intención propuesta y validada, o el motivo de rechazo si el Maestro de Juego no responde."""
    try:
        with model_slot(gm, campaign.owner_id):
            return validate_intent(gm.interpret(_interpret_context(campaign), text))
    except ModelBusy as busy:
        logger.warning('Sin plaza para interpretar el turno %s', turn.pk)
        return in_language(campaign, PLAYER_BUSY if busy.own else GM_BUSY)
    except GameMasterUnavailable:
        logger.warning('Maestro de Juego no disponible en el turno %s', turn.pk, exc_info=True)
        return in_language(campaign, GM_UNAVAILABLE)
    except Exception as error:  # noqa: BLE001 - IntentError o respuesta inutilizable del modelo
        level = logging.INFO if isinstance(error, IntentError) else logging.WARNING
        logger.log(level, 'Intención inválida o error del intérprete en el turno %s', turn.pk, exc_info=True)
        return Intent('clarify', clarification=in_language(campaign, FALLBACK_CLARIFICATION))
    finally:
        _record_call(turn, gm)


# Ordinales con que el jugador puede señalar a un enemigo («el segundo lobo», «the third wolf»).
_ORDINALS = {
    1: {'primer', 'primero', 'primera', 'first'}, 2: {'segundo', 'segunda', 'second'},
    3: {'tercer', 'tercero', 'tercera', 'third'}, 4: {'cuarto', 'cuarta', 'fourth'},
    5: {'quinto', 'quinta', 'fifth'},
}


def _names_foe(text: str, ref: str) -> bool:
    """¿Señala el texto a este enemigo concreto? Por su referencia («lobo_2»), su número o un ordinal."""
    lowered = text.lower()
    if ref.lower() in lowered:
        return True
    number = ref.rpartition('_')[2]
    words = set(re.findall(r'\w+', lowered))
    return number.isdigit() and (number in words or bool(words & _ORDINALS.get(int(number), set())))


def _check_target(campaign: Campaign, intent: Intent, text: str) -> Intent:
    """Si hay varios enemigos iguales y el texto no dice cuál, se pregunta en vez de dejar que el
    modelo elija uno al azar (S7: el objetivo lo decide el jugador, no el modelo)."""
    if intent.action != 'attack':
        return intent
    foes = list(campaign.foes.filter(active=True).order_by('id'))
    target = next((f for f in foes if f.ref == intent.target_id), None)
    if target is None:
        return intent  # el motor lo rechaza con su propio motivo
    twins = [f for f in foes if f.name == target.name]
    if len(twins) < 2 or _names_foe(text, target.ref):
        return intent
    example = foe_label(campaign, twins[0].name, twins[0].ref).lower()
    return Intent('clarify', clarification=in_language(campaign, WHICH_FOE) % {'example': example})


def submit_turn(
    campaign: Campaign, *, request_id: uuid.UUID, text: str, expected_revision: int,
    gm=None, dice: DiceRoller | None = None, narrate: bool = True,
) -> Turn:
    """Procesa una acción de texto libre del jugador. La autorización de la partida es previa.

    Con `narrate=False` devuelve el turno en cuanto el motor lo resuelve y la narración queda
    pendiente para otra petición (la página la pide sola: así ninguna petición espera dos
    llamadas al modelo). Las aclaraciones se completan siempre, porque no usan el modelo.
    """
    text = (text or '').strip()
    if not text:
        raise TurnError(_('Escribe qué quieres hacer.'))
    if len(text) > MAX_TEXT_LEN:
        raise TurnError(_('La acción no puede superar %(max)d caracteres.') % {'max': MAX_TEXT_LEN})
    if '\x00' in text:  # PostgreSQL no guarda el carácter nulo: sería un error 500, no un rechazo
        raise TurnError(_('La acción tiene caracteres no válidos.'))
    existing = Turn.objects.filter(campaign=campaign, request_id=request_id).first()
    if existing is not None:  # reenvío: ni cuenta para el límite ni repite efectos
        if existing.player_text != text:
            raise TurnConflict(_('Este identificador de petición ya se usó con otra acción.'))
        return existing
    if reason := turn_limit_reason(campaign.owner_id):
        raise TurnError(reason)
    gm = gm or get_game_master()
    dice = dice or RandomDice()

    turn, created = _claim(campaign, request_id, text, expected_revision)
    if not created:
        if turn.player_text != text:
            raise TurnConflict(_('Este identificador de petición ya se usó con otra acción.'))
        return turn  # reenvío idempotente: no se repiten efectos

    if reason := _precheck(turn, campaign):
        return _reject(turn, reason)

    # Se lee el estado fresco de la BD (la instancia recibida puede estar en caché).
    if Hero.objects.filter(campaign=campaign, hp__lte=0).exists():
        # Héroe moribundo: la única acción posible es intentar estabilizarse; no se interpreta
        # el texto (ni se gasta una llamada al modelo).
        intent = Intent(STABILIZE)
    else:
        intent = _interpret(turn, campaign, gm, text)  # sin bloqueos de BD
        if isinstance(intent, str):
            return _reject(turn, intent)
        intent = _check_target(campaign, intent, text)

    try:
        turn = _resolve(turn, intent, dice)
    except Exception:  # noqa: BLE001 - la transacción se deshizo: el turno no tuvo efectos
        logger.exception('Error interno al resolver el turno %s', turn.pk)
        return _reject(Turn.objects.get(pk=turn.pk), in_language(campaign, INTERNAL_ERROR), intent)
    if narrate or intent.action == 'clarify':
        return narrate_turn(turn, gm)
    return turn


def action_label(campaign: Campaign, intent: Intent) -> str:
    """Cómo aparece en el chat la acción de un botón, en el idioma del jugador: «Ir a la Posada»."""
    language = campaign_language(campaign)
    params = {'times': f' ×{intent.quantity}' if (intent.quantity or 1) > 1 else ''}
    if intent.place_id:
        params['place'] = place_names([intent.place_id], language).get(intent.place_id, intent.place_id)
    if intent.item_id:
        params['item'] = item_names([intent.item_id], language).get(intent.item_id, intent.item_id)
    return in_language(campaign, ACTION_LABELS[intent.action]) % params


def _tell_facts(turn: Turn) -> Turn:
    """Cierra un turno de botón sin el Maestro de Juego: los hechos confirmados y, al llegar a un
    lugar, su descripción tal como la escribió quien creó el mundo."""
    campaign = turn.campaign
    language = campaign_language(campaign)
    parts = [' '.join(event_lines(campaign.hero.name, _localized_events(campaign, turn.events), language))]
    for event in turn.events:
        if event.get('type') == 'move':
            place = Place.objects.filter(slug=event['place']).first()
            if place is not None and place.description_in(language):
                parts.append(place.description_in(language))
    turn.narration = '\n\n'.join(p for p in parts if p)
    turn.status = Turn.Status.COMPLETE
    turn.save(update_fields=['narration', 'status', 'updated_at'])
    return turn


def submit_action(
    campaign: Campaign, *, request_id: uuid.UUID, intent: Intent, expected_revision: int,
    dice: DiceRoller | None = None,
) -> Turn:
    """Acción de un botón de la partida (moverse, comprar, vender, equiparse, quitarse algo).

    Mismas garantías que `submit_turn` (idempotente por `request_id`, revisión vigente, una sola
    transacción con la partida bloqueada), pero sin llamar al modelo: no espera plaza, y su límite
    de acciones es otro, el de los botones (B7). La autorización de la partida es previa.
    """
    if intent.action not in WORLD_ACTIONS:
        raise TurnError(str(ACTION_NOT_ALLOWED))
    text = action_label(campaign, intent)
    existing = Turn.objects.filter(campaign=campaign, request_id=request_id).first()
    if existing is not None:  # reenvío (doble clic): ni cuenta para el límite ni repite efectos
        if existing.player_text != text:
            raise TurnConflict(_('Este identificador de petición ya se usó con otra acción.'))
        return existing
    if reason := turn_limit_reason(campaign.owner_id, Turn.Source.ACTION):
        raise TurnError(reason)
    turn, created = _claim(campaign, request_id, text, expected_revision, source=Turn.Source.ACTION)
    if not created:
        if turn.player_text != text:
            raise TurnConflict(_('Este identificador de petición ya se usó con otra acción.'))
        return turn  # reenvío (doble clic): no se repiten efectos
    if reason := _precheck(turn, campaign):
        return _reject(turn, reason)
    try:
        turn = _resolve(turn, intent, dice or RandomDice())
    except Exception:  # noqa: BLE001 - la transacción se deshizo: el turno no tuvo efectos
        logger.exception('Error interno al resolver la acción %s', turn.pk)
        return _reject(Turn.objects.get(pk=turn.pk), in_language(campaign, INTERNAL_ERROR), intent)
    if turn.status == Turn.Status.PENDING_NARRATION:
        return _tell_facts(turn)
    return turn


def retry_narration(turn: Turn, gm=None) -> Turn:
    """Vuelve a pedir la narración de un turno ya resuelto (botón «Reintentar narración»)."""
    return narrate_turn(turn, gm)


def spawn_foe(campaign: Campaign, monster_key: str) -> Foe:
    """Añade un enemigo a la escena (cambia el estado: sube la revisión)."""
    if monster_key not in MONSTERS:
        raise ValueError(f'Monstruo desconocido: {monster_key!r}')
    monster = MONSTERS[monster_key]
    with transaction.atomic():
        locked = Campaign.objects.select_for_update().get(pk=campaign.pk)
        # Siguiente número libre (no «cuántos hay + 1»: si se borró uno, chocaría).
        taken = [ref.removeprefix(f'{monster_key}_') for ref in
                 locked.foes.filter(ref__startswith=f'{monster_key}_').values_list('ref', flat=True)]
        number = max((int(n) for n in taken if n.isdigit()), default=0) + 1
        foe = Foe.objects.create(
            campaign=locked, ref=f'{monster_key}_{number}', monster=monster_key, name=monster.name,
            hp=monster.hp, max_hp=monster.hp, armor_class=monster.armor_class,
            attack_bonus=monster.attack_bonus, damage=str(monster.damage),
            xp_reward=monster.xp_reward, initiative_bonus=monster.initiative_bonus,
        )
        locked.revision += 1
        locked.save(update_fields=['revision', 'updated_at'])
    campaign.revision = locked.revision
    return foe
