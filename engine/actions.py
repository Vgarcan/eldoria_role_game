"""Acciones del jugador: intención validada, precondiciones y resolución.

El intérprete (IA o falso) solo PROPONE una intención como diccionario. Aquí se valida con
un esquema estricto (acciones enumeradas, campos extra prohibidos, tipos y tamaños) y el
motor decide el resultado. El modelo nunca fija PV, recompensas ni cambios de estado.

Con enemigos en pie hay combate y cada acción que lo mueve (atacar, una prueba, huir) es
una ronda completa por orden de iniciativa (engine/combat.py). Conversar o pedir una
aclaración no gastan tiempo. Cada resultado dice cuánto tiempo de juego ha pasado.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from .catalog import SKILLS
from .character import recalculated_mana, skill_bonus
from .combat import RoundResult, attack_event, roll_event, run_round, standing
from .dice import DiceRoller
from .results import LevelUp
from .rules import actions_per_turn, grant_xp, resolve_attack, resolve_check
from .ruleset import AE_RULESET, Difficulty, Ruleset
from .state import FoeState, HeroProgress, HeroState

ACTIONS = ('converse', 'skill_check', 'attack', 'flee', 'rest', 'clarify')  # las que puede proponer el intérprete
STABILIZE = 'stabilize'  # interna: la fuerza el servicio cuando el héroe está moribundo
STABILIZE_SKILL = 'sanacion_hierbas'
FLEE_SKILL = 'atletismo'
ALLOWED_FIELDS = frozenset({'action', 'skill', 'difficulty', 'target_id', 'clarification'})
MAX_ID_LEN = 40
MAX_CLARIFICATION_LEN = 200
DEFAULT_DIFFICULTY = AE_RULESET.default_difficulty
VALID_DIFFICULTIES = tuple(int(d) for d in Difficulty)
# S7: el modelo solo puede dejar la dificultad normal o subirla; nunca bajarla.
MODEL_DIFFICULTIES = (DEFAULT_DIFFICULTY, int(Difficulty.HARD))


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
    'flee': (frozenset(), frozenset()),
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


def validate_intent(raw: object, rules: Ruleset = AE_RULESET) -> Intent:
    """Valida una intención en bruto propuesta por el intérprete. Lanza IntentError.

    S7: la dificultad de una prueba la decide el motor. El modelo solo puede subirla a
    «difícil»; cualquier otra que proponga (por ejemplo «fácil», porque el jugador lo dice)
    se queda en la normal.
    """
    if not isinstance(raw, dict):
        raise IntentError('La intención debe ser un objeto')
    extra = set(raw) - ALLOWED_FIELDS
    if extra:
        raise IntentError(f'Campos no permitidos: {sorted(extra)}')
    if raw.get('action') not in ACTIONS:  # «stabilize» no la puede proponer el intérprete
        raise IntentError(f'Acción desconocida: {raw.get("action")!r}')
    data = {k: raw.get(k) for k in ALLOWED_FIELDS}
    proposed = data['difficulty']
    if data['action'] == 'skill_check':
        if proposed is None:
            data['difficulty'] = rules.default_difficulty
        elif type(proposed) is int and proposed in VALID_DIFFICULTIES:
            data['difficulty'] = int(Difficulty.HARD) if proposed >= Difficulty.HARD else rules.default_difficulty
    return Intent(**data)


# ---------------------------------------------------------------- Resolución
@dataclass(frozen=True)
class TurnOutcome:
    hero: HeroProgress                 # nivel, PX, PV y PV máx. después de la acción
    foes: tuple[FoeState, ...]         # todos los enemigos tras la acción, con su iniciativa
    defeated: tuple[str, ...]          # refs de enemigos derrotados en esta acción
    level_ups: tuple[LevelUp, ...]
    events: tuple[dict, ...]           # registro serializable con los dados reales
    state_changed: bool
    mp: int | None = None              # maná tras la acción (None = sin cambios)
    max_mp: int | None = None          # maná máximo tras la acción (None = sin cambios)
    hero_initiative: int | None = None  # iniciativa del héroe tras la acción (None = fuera de combate)
    fled: tuple[str, ...] = ()         # refs de enemigos que se quedan atrás porque el héroe huyó
    elapsed_seconds: int = 0           # tiempo de juego que ha pasado


def _check_event(dice: DiceRoller, hero: HeroState, skill: str, difficulty: int, rules: Ruleset,
                 kind: str = 'skill_check') -> dict:
    bonus = skill_bonus(hero.attrs, hero.class_key, skill, hero.skills)
    check = resolve_check(dice, bonus=bonus, difficulty=difficulty, rules=rules)
    return {
        'type': kind, 'skill': skill, 'bonus': bonus, 'roll': roll_event(check.roll),
        'difficulty': check.difficulty, 'success': check.success, 'margin': check.margin,
    }


def _after_round(dice: DiceRoller, hero: HeroState, round_: RoundResult, rules: Ruleset,
                 before: Sequence[dict] = ()) -> TurnOutcome:
    """PX por los enemigos derrotados en la ronda, subidas de nivel y maná."""
    progress = HeroProgress(hero.level, hero.xp, round_.hero.hp, hero.max_hp)
    events = [*before, *round_.events]
    level_ups: tuple[LevelUp, ...] = ()
    mp = max_mp = None
    if round_.defeated:
        reward = sum(f.xp_reward for f in round_.foes if f.ref in round_.defeated)
        xp = grant_xp(dice, progress, reward, fue_bonus=hero.attrs.fue_bonus, rules=rules)
        after = xp.after
        if progress.hp <= 0:
            # Regla propia: si cae en la misma ronda en que sube de nivel, sube su salud
            # máxima pero no recobra el sentido.
            after = replace(after, hp=progress.hp)
        progress, level_ups = after, xp.level_ups
        if xp.xp_gained:  # en el nivel máximo no se ganan PX: no se anuncian
            events.append({'type': 'xp', 'amount': xp.xp_gained})
        for lu in level_ups:
            events.append({
                'type': 'level_up', 'level': lu.new_level, 'hp_roll': roll_event(lu.hp_roll),
                'hp_gained': lu.hp_gained, 'attribute_points': lu.attribute_points,
                'skill_points': lu.skill_points,
            })
        if level_ups:  # el maná máximo cambia con el nivel; el actual, lo mismo
            mp, max_mp = recalculated_mana(hero.class_key, hero.attrs, progress.level, hero.mp, hero.max_mp)
    return TurnOutcome(progress, round_.foes, round_.defeated, level_ups, tuple(events), state_changed=True,
                       mp=mp, max_mp=max_mp, hero_initiative=round_.hero_initiative,
                       elapsed_seconds=rules.round_seconds)


def _stabilize(dice: DiceRoller, hero: HeroState, foes: tuple[FoeState, ...], rules: Ruleset) -> TurnOutcome:
    """Héroe moribundo (PV 0 a −9): prueba de Sanación/Hierbas contra 10.

    Éxito: recobra el sentido con 1 PV. Fallo: pierde 1 PV (a −10 muere). Los enemigos no
    actúan mientras tanto. DECISIÓN DE DISEÑO: el manual no define estabilizar (ver
    docs/reglas_aventuras_epicas.md).
    """
    event = _check_event(dice, hero, STABILIZE_SKILL, rules.stabilize_dc, rules)
    hp = 1 if event['success'] else max(hero.hp - 1, rules.hero_dies_at)
    events = [{'type': 'stabilized' if event['success'] else 'bleeding', 'roll': event['roll'],
               'difficulty': event['difficulty'], 'bonus': event['bonus'], 'hp_after': hp}]
    if hp <= rules.hero_dies_at:
        events.append({'type': 'hero_dead', 'target': hero.name})
    progress = HeroProgress(hero.level, hero.xp, hp, hero.max_hp)
    return TurnOutcome(progress, foes, (), (), tuple(events), state_changed=True,
                       hero_initiative=hero.initiative, elapsed_seconds=rules.round_seconds)


def _nothing(dice, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent, rules: Ruleset) -> TurnOutcome:
    """Conversar o pedir una aclaración: sin efecto mecánico y sin gastar tiempo, ni en combate."""
    return TurnOutcome(hero.progress, foes, (), (), (), state_changed=False, hero_initiative=hero.initiative)


def _rest(dice, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent, rules: Ruleset) -> TurnOutcome:
    """Descanso: recupera todos los PV y el maná. Solo sin enemigos en pie.

    DECISIÓN DE DISEÑO PROVISIONAL: el manual no define el descanso; dura `rules.rest_seconds`
    y su coste en acciones diarias llegará con el sistema de jornada.
    """
    if standing(foes):
        raise ActionError('No puedes descansar con enemigos cerca', 'rest_with_foes')
    if hero.hp >= hero.max_hp and hero.mp >= hero.max_mp:
        raise ActionError(f'{hero.name} ya está completamente descansado', 'already_rested', hero=hero.name)
    event = {'type': 'rest', 'hp_restored': hero.max_hp - hero.hp, 'mp_restored': hero.max_mp - hero.mp}
    progress = HeroProgress(hero.level, hero.xp, hero.max_hp, hero.max_hp)
    return TurnOutcome(progress, foes, (), (), (event,), state_changed=True, mp=hero.max_mp,
                       elapsed_seconds=rules.rest_seconds)


def _skill_check(dice: DiceRoller, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent,
                 rules: Ruleset) -> TurnOutcome:
    if not standing(foes):
        event = _check_event(dice, hero, intent.skill, intent.difficulty, rules)
        return TurnOutcome(hero.progress, foes, (), (), (event,), state_changed=True,
                           elapsed_seconds=rules.skill_check_seconds)

    def act(hero_c, current):  # en combate, la prueba gasta la ronda del héroe
        return hero_c, current, [_check_event(dice, hero, intent.skill, intent.difficulty, rules)]

    return _after_round(dice, hero, run_round(dice, hero, foes, act, rules), rules)


def _attack(dice: DiceRoller, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent,
            rules: Ruleset) -> TurnOutcome:
    target = next((f for f in foes if f.ref == intent.target_id), None)
    if target is None:
        raise ActionError(f'No hay ningún objetivo «{intent.target_id}» a la vista', 'no_target',
                          target=intent.target_id)
    if target.combatant.is_down:  # ya derrotado: ni se le puede volver a vencer ni da PX
        raise ActionError(f'{target.combatant.name} ya está fuera de combate', 'target_down',
                          target=target.combatant.name)
    attacks = actions_per_turn(hero.level, rules)

    def act(hero_c, current):
        """Ataca al objetivo; con acciones extra, si ya cayó, sigue con el primer enemigo en pie."""
        by_ref = {f.ref: f for f in current}
        events, aim = [], target.ref
        for _ in range(attacks):
            foe = by_ref[aim]
            if foe.combatant.is_down:
                foe = next((f for f in by_ref.values() if not f.combatant.is_down), None)
                if foe is None:
                    break
                aim = foe.ref
            result = resolve_attack(dice, hero_c, foe.combatant, rules)
            events.append(attack_event(result, target_ref=foe.ref))
            by_ref[foe.ref] = replace(foe, combatant=result.target_after)
            if result.target_after.is_down:
                events.append({'type': 'foe_defeated', 'target': foe.combatant.name, 'ref': foe.ref})
        return hero_c, tuple(by_ref.values()), events

    return _after_round(dice, hero, run_round(dice, hero, foes, act, rules), rules)


def _flee(dice: DiceRoller, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent,
          rules: Ruleset) -> TurnOutcome:
    """Huir: prueba de Atletismo contra `rules.flee_dc` antes de que nadie actúe.

    Éxito: escapa sin daño y los enemigos se quedan atrás (salen de la escena, sin PX).
    Fallo: pierde la ronda y todos los enemigos en pie le atacan.
    """
    if not standing(foes):
        raise ActionError('No hay ningún combate del que huir', 'no_combat')
    event = _check_event(dice, hero, FLEE_SKILL, rules.flee_dc, rules, kind='flee')
    if event['success']:
        fled = tuple(f.ref for f in standing(foes))
        return TurnOutcome(hero.progress, foes, (), (), (event,), state_changed=True, fled=fled,
                           elapsed_seconds=rules.round_seconds)
    round_ = run_round(dice, hero, foes, lambda hero_c, current: (hero_c, current, []), rules)
    return _after_round(dice, hero, round_, rules, before=(event,))


# Tabla explícita: una acción sin entrada aquí se rechaza, nunca se resuelve como otra.
_HANDLERS = {
    'converse': _nothing,
    'clarify': _nothing,
    'rest': _rest,
    'skill_check': _skill_check,
    'attack': _attack,
    'flee': _flee,
}


def resolve_intent(
    dice: DiceRoller, hero: HeroState, foes: Sequence[FoeState], intent: Intent, rules: Ruleset = AE_RULESET,
) -> TurnOutcome:
    """Resuelve una intención validada. Ante una entrada inválida solo lanza EngineError."""
    if not isinstance(intent, Intent):
        raise IntentError('Se esperaba una intención validada (Intent)')
    foes = tuple(foes)
    if hero.initiative is None or not standing(foes):
        # Fuera de combate nadie conserva iniciativa: el próximo combate la tira de nuevo.
        hero = replace(hero, initiative=None)
        foes = tuple(replace(f, initiative=None) for f in foes)
    combatant = hero.combatant_for(rules)
    if combatant.is_dead:
        raise ActionError(f'{hero.name} ha muerto', 'hero_dead', hero=hero.name)
    if combatant.is_down:
        if intent.action != STABILIZE:
            raise ActionError(f'{hero.name} está inconsciente y moribundo: solo puede intentar estabilizarse',
                              'hero_down', hero=hero.name)
        return _stabilize(dice, hero, foes, rules)
    if intent.action == STABILIZE:
        raise ActionError(f'{hero.name} no está moribundo', 'not_down', hero=hero.name)

    handler = _HANDLERS.get(intent.action)
    if handler is None:
        raise ActionError(f'Acción sin resolver: {intent.action!r}', 'unknown_action', action=intent.action)
    return handler(dice, hero, foes, intent, rules)
