"""Acciones del jugador: intención validada, precondiciones y resolución.

El intérprete (IA o falso) solo PROPONE una intención como diccionario. Aquí se valida con
un esquema estricto (acciones enumeradas, campos extra prohibidos, tipos y tamaños) y el
motor decide el resultado. El modelo nunca fija PV, recompensas ni cambios de estado.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .catalog import SKILLS
from .character import hero_max_mana, skill_bonus
from .dice import DiceRoll, DiceRoller
from .results import LevelUp
from .rules import Difficulty, grant_xp, resolve_check, resolve_combat_round
from .state import FoeState, HeroProgress, HeroState

ACTIONS = ('converse', 'skill_check', 'attack', 'rest', 'clarify')  # las que puede proponer el intérprete
STABILIZE = 'stabilize'  # interna: la fuerza el servicio cuando el héroe está moribundo
STABILIZE_SKILL = 'sanacion_hierbas'
STABILIZE_DC = int(Difficulty.EASY)
ALLOWED_FIELDS = frozenset({'action', 'skill', 'difficulty', 'target_id', 'clarification'})
MAX_ID_LEN = 40
MAX_CLARIFICATION_LEN = 200
DEFAULT_DIFFICULTY = int(Difficulty.MEDIUM)
VALID_DIFFICULTIES = tuple(int(d) for d in Difficulty)


class EngineError(ValueError):
    """Error del motor: lo único que `resolve_intent` puede lanzar ante una entrada inválida."""


class IntentError(EngineError):
    """La intención propuesta no cumple el esquema."""


class ActionError(EngineError):
    """La acción es válida pero no puede ejecutarse ahora (precondición del juego).

    El mensaje va en español. `code` y `params` permiten a la aplicación mostrar el motivo
    en el idioma de la partida sin que el motor dependa de ningún sistema de traducción.
    """

    def __init__(self, message: str, code: str = '', **params):
        super().__init__(message)
        self.code = code
        self.params = params


# Campos que exige y que admite cada acción (además de `action`).
_FIELDS = {
    'converse': (frozenset(), frozenset()),
    'rest': (frozenset(), frozenset()),
    'skill_check': (frozenset({'skill'}), frozenset({'skill', 'difficulty'})),
    'attack': (frozenset({'target_id'}), frozenset({'target_id'})),
    'clarify': (frozenset({'clarification'}), frozenset({'clarification'})),
    STABILIZE: (frozenset(), frozenset()),
}


def _text(value, field: str, max_len: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise IntentError(f'{field} debe ser un texto no vacío')
    if len(value) > max_len:
        raise IntentError(f'{field} supera {max_len} caracteres')
    return value.strip()


@dataclass(frozen=True)
class Intent:
    """Intención ya validada: no se puede construir una que no cumpla el esquema.

    Así `resolve_intent` nunca recibe datos que le hagan fallar con errores de Python.
    """

    action: str
    skill: str | None = None
    difficulty: int | None = None
    target_id: str | None = None
    clarification: str | None = None

    def __post_init__(self):
        if not isinstance(self.action, str) or self.action not in _FIELDS:
            raise IntentError(f'Acción desconocida: {self.action!r}')
        needed, allowed = _FIELDS[self.action]
        given = {k for k in ('skill', 'difficulty', 'target_id', 'clarification') if getattr(self, k) is not None}
        if not needed <= given:
            raise IntentError(f'{self.action} requiere {sorted(needed - given)}')
        if given - allowed:
            raise IntentError(f'{self.action} no admite {sorted(given - allowed)}')

        if self.action == 'skill_check':
            if not isinstance(self.skill, str) or self.skill not in SKILLS:
                raise IntentError(f'Habilidad desconocida: {self.skill!r}')
            difficulty = DEFAULT_DIFFICULTY if self.difficulty is None else self.difficulty
            # type() y no isinstance(): ni True ni 15.0 son una dificultad.
            if type(difficulty) is not int or difficulty not in VALID_DIFFICULTIES:
                raise IntentError(f'Dificultad no válida: {difficulty!r}')
            object.__setattr__(self, 'difficulty', difficulty)
        elif self.action == 'attack':
            object.__setattr__(self, 'target_id', _text(self.target_id, 'target_id', MAX_ID_LEN))
        elif self.action == 'clarify':
            object.__setattr__(self, 'clarification',
                               _text(self.clarification, 'clarification', MAX_CLARIFICATION_LEN))

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v is not None}


def validate_intent(raw: object) -> Intent:
    """Valida una intención en bruto propuesta por el intérprete. Lanza IntentError."""
    if not isinstance(raw, dict):
        raise IntentError('La intención debe ser un objeto')
    extra = set(raw) - ALLOWED_FIELDS
    if extra:
        raise IntentError(f'Campos no permitidos: {sorted(extra)}')
    if raw.get('action') not in ACTIONS:  # «stabilize» no la puede proponer el intérprete
        raise IntentError(f'Acción desconocida: {raw.get("action")!r}')
    return Intent(**{k: raw.get(k) for k in ALLOWED_FIELDS})


# ---------------------------------------------------------------- Resolución
@dataclass(frozen=True)
class TurnOutcome:
    hero: HeroProgress                 # nivel, PX, PV y PV máx. después de la acción
    foes: tuple[FoeState, ...]         # todos los enemigos tras la acción
    defeated: tuple[str, ...]          # refs de enemigos derrotados en esta acción
    level_ups: tuple[LevelUp, ...]
    events: tuple[dict, ...]           # registro serializable con los dados reales
    state_changed: bool
    mp: int | None = None              # maná tras la acción (None = sin cambios)
    max_mp: int | None = None          # maná máximo tras la acción (None = sin cambios)


def _roll(roll: DiceRoll) -> dict:
    return {'dice': list(roll.rolls), 'text': roll.describe(), 'total': roll.total}


def _attack_event(result) -> dict:
    return {
        'type': 'attack',
        'attacker': result.attacker,
        'target': result.target_before.name,
        'roll': _roll(result.attack_roll),
        'target_ac': result.target_armor_class,
        'critical': result.critical,
        'hit': result.hit,
        'damage_roll': _roll(result.damage_roll) if result.damage_roll else None,
        'damage': result.damage,
        'target_hp_after': result.target_after.hp,
    }


def _stabilize(dice: DiceRoller, hero: HeroState, foes: tuple[FoeState, ...]) -> TurnOutcome:
    """Héroe moribundo (PV 0 a −9): prueba de Sanación/Hierbas contra 10.

    Éxito: recobra el sentido con 1 PV. Fallo: pierde 1 PV (a −10 muere).
    DECISIÓN DE DISEÑO: el manual no define estabilizar (ver docs/reglas_aventuras_epicas.md).
    """
    c = hero.combatant
    bonus = skill_bonus(hero.attrs, hero.class_key, STABILIZE_SKILL, hero.skills)
    check = resolve_check(dice, bonus=bonus, difficulty=STABILIZE_DC)
    events = []
    if check.success:
        hp = 1
        events.append({'type': 'stabilized', 'roll': _roll(check.roll), 'difficulty': STABILIZE_DC,
                       'bonus': bonus, 'hp_after': hp})
    else:
        hp = c.hp - 1
        events.append({'type': 'bleeding', 'roll': _roll(check.roll), 'difficulty': STABILIZE_DC,
                       'bonus': bonus, 'hp_after': hp})
        if hp <= c.dies_at:
            events.append({'type': 'hero_dead', 'target': hero.name})
    progress = HeroProgress(hero.level, hero.xp, hp, c.max_hp)
    return TurnOutcome(progress, foes, (), (), tuple(events), state_changed=True)


def _rest(hero: HeroState, foes: tuple[FoeState, ...]) -> TurnOutcome:
    """Descanso: recupera todos los PV y el maná. Solo sin enemigos a la vista.

    DECISIÓN DE DISEÑO PROVISIONAL: el manual no define el descanso; el coste real
    (tiempo, acciones diarias) llegará con el sistema de jornada.
    """
    c = hero.combatant
    if foes:
        raise ActionError('No puedes descansar con enemigos cerca', 'rest_with_foes')
    if c.hp >= c.max_hp and hero.mp >= hero.max_mp:
        raise ActionError(f'{hero.name} ya está completamente descansado', 'already_rested', hero=hero.name)
    event = {'type': 'rest', 'hp_restored': c.max_hp - c.hp, 'mp_restored': hero.max_mp - hero.mp}
    progress = HeroProgress(hero.level, hero.xp, c.max_hp, c.max_hp)
    return TurnOutcome(progress, foes, (), (), (event,), state_changed=True, mp=hero.max_mp)


def _nothing(dice: DiceRoller, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent) -> TurnOutcome:
    """Conversar o pedir una aclaración: sin efecto mecánico."""
    return TurnOutcome(hero.progress, foes, (), (), (), state_changed=False)


def _skill_check(dice: DiceRoller, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent) -> TurnOutcome:
    bonus = skill_bonus(hero.attrs, hero.class_key, intent.skill, hero.skills)
    check = resolve_check(dice, bonus=bonus, difficulty=intent.difficulty)
    event = {
        'type': 'skill_check', 'skill': intent.skill, 'bonus': bonus,
        'roll': _roll(check.roll), 'difficulty': check.difficulty,
        'success': check.success, 'margin': check.margin,
    }
    return TurnOutcome(hero.progress, foes, (), (), (event,), state_changed=False)


def _attack(dice: DiceRoller, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent) -> TurnOutcome:
    target = next((f for f in foes if f.ref == intent.target_id), None)
    if target is None:
        raise ActionError(f'No hay ningún objetivo «{intent.target_id}» a la vista', 'no_target', target=intent.target_id)
    if target.combatant.is_down:  # ya derrotado: ni se le puede volver a vencer ni da PX
        raise ActionError(f'{target.combatant.name} ya está fuera de combate', 'target_down',
                          target=target.combatant.name)

    # Simplificación: solo el objetivo contraataca; el resto de enemigos no actúa.
    round_ = resolve_combat_round(dice, hero.combatant, target.combatant)
    events = [_attack_event(round_.player_attack)]
    if round_.enemy_attack:
        events.append(_attack_event(round_.enemy_attack))

    progress = HeroProgress(hero.level, hero.xp, round_.player_after.hp, hero.combatant.max_hp)
    level_ups: tuple[LevelUp, ...] = ()
    defeated: tuple[str, ...] = ()
    mp = max_mp = None

    # Victoria: el objetivo estaba en pie (comprobado arriba) y ha caído en esta ronda.
    if round_.outcome == 'victory':
        defeated = (target.ref,)
        events.append({'type': 'foe_defeated', 'target': target.combatant.name})
        xp = grant_xp(dice, progress, target.xp_reward, fue_bonus=hero.attrs.fue_bonus)
        progress, level_ups = xp.after, xp.level_ups
        if xp.xp_gained:  # en el nivel máximo no se ganan PX: no se anuncian
            events.append({'type': 'xp', 'amount': xp.xp_gained})
        for lu in level_ups:
            events.append({
                'type': 'level_up', 'level': lu.new_level, 'hp_roll': _roll(lu.hp_roll),
                'hp_gained': lu.hp_gained, 'attribute_points': lu.attribute_points,
                'skill_points': lu.skill_points,
            })
        if level_ups:  # el maná máximo crece con el nivel; el actual sube lo mismo
            max_mp = hero_max_mana(hero.class_key, hero.attrs, progress.level)
            mp = min(max_mp, hero.mp + max(0, max_mp - hero.max_mp))
    elif round_.outcome == 'defeat':
        dead = round_.player_after.is_dead
        events.append({'type': 'hero_dead' if dead else 'hero_down', 'target': hero.name})

    new_foes = tuple(
        FoeState(f.ref, round_.enemy_after, f.xp_reward) if f.ref == target.ref else f
        for f in foes
    )
    return TurnOutcome(progress, new_foes, defeated, level_ups, tuple(events), state_changed=True,
                       mp=mp, max_mp=max_mp)


def _rest_handler(dice: DiceRoller, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent) -> TurnOutcome:
    return _rest(hero, foes)


# Tabla explícita: una acción sin entrada aquí se rechaza, nunca se resuelve como otra.
_HANDLERS = {
    'converse': _nothing,
    'clarify': _nothing,
    'rest': _rest_handler,
    'skill_check': _skill_check,
    'attack': _attack,
}


def resolve_intent(
    dice: DiceRoller, hero: HeroState, foes: Sequence[FoeState], intent: Intent,
) -> TurnOutcome:
    """Resuelve una intención validada. Ante una entrada inválida solo lanza EngineError."""
    if not isinstance(intent, Intent):
        raise IntentError('Se esperaba una intención validada (Intent)')
    foes = tuple(foes)
    if hero.combatant.is_dead:
        raise ActionError(f'{hero.name} ha muerto', 'hero_dead', hero=hero.name)
    if hero.combatant.is_down:
        if intent.action != STABILIZE:
            raise ActionError(f'{hero.name} está inconsciente y moribundo: solo puede intentar estabilizarse',
                              'hero_down', hero=hero.name)
        return _stabilize(dice, hero, foes)
    if intent.action == STABILIZE:
        raise ActionError(f'{hero.name} no está moribundo', 'not_down', hero=hero.name)

    handler = _HANDLERS.get(intent.action)
    if handler is None:
        raise ActionError(f'Acción sin resolver: {intent.action!r}', 'unknown_action', action=intent.action)
    return handler(dice, hero, foes, intent)
