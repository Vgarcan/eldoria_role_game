"""Acciones del jugador: intención validada, precondiciones y resolución.

El intérprete (IA o falso) solo PROPONE una intención como diccionario. Aquí se valida con
un esquema estricto (acciones enumeradas, campos extra prohibidos, tipos y tamaños) y el
motor decide el resultado. El modelo nunca fija PV, recompensas ni cambios de estado.

Con enemigos en pie hay combate y cada acción que lo mueve (atacar, una prueba, huir) es
una ronda completa por orden de iniciativa (engine/combat.py). Conversar o pedir una
aclaración no gastan tiempo. Cada resultado dice cuánto tiempo de juego ha pasado.

Las acciones del mundo (moverse, comprar, vender, equiparse y quitarse equipo) llegan de los
botones de la partida, no del intérprete, y solo se pueden hacer sin enemigos en pie. Lo que
necesitan saber del sitio (caminos, ofertas del comerciante) llega en `Surroundings`.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType

from .catalog import CLASSES, SKILLS, WEAPONS
from .character import UNARMED, Loadout, recalculated_mana, skill_bonus
from .combat import RoundResult, attack_event, roll_event, run_round, standing
from .dice import DiceRoller
from .economy import buy_price, sell_price
from .results import LevelUp
from .rules import actions_per_turn, grant_xp, resolve_attack, resolve_check, xp_to_next_level
from .ruleset import AE_RULESET, Difficulty, Ruleset
from .state import Carried, FoeState, HeroProgress, HeroState, ItemSpec, Surroundings

ACTIONS = ('converse', 'skill_check', 'attack', 'flee', 'rest', 'clarify')  # las que puede proponer el intérprete
# Acciones del mundo: las construye la aplicación desde los botones; el intérprete no puede proponerlas.
WORLD_ACTIONS = ('move', 'buy', 'sell', 'equip', 'unequip')
STABILIZE = 'stabilize'  # interna: la fuerza el servicio cuando el héroe está moribundo
STABILIZE_SKILL = 'sanacion_hierbas'
FLEE_SKILL = 'atletismo'
ALLOWED_FIELDS = frozenset({'action', 'skill', 'difficulty', 'target_id', 'clarification'})
MAX_ID_LEN = 40
MAX_QUANTITY = AE_RULESET.max_quantity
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


class StateError(EngineError):
    """El estado recibido no cumple las reglas (por ejemplo, datos editados a mano): no se resuelve
    nada. La aplicación lo muestra con el código `invalid_state`."""

    code = 'invalid_state'
    params = MappingProxyType({})


def check_state(hero: HeroState, foes: Sequence[FoeState] = (), rules: Ruleset = AE_RULESET) -> None:
    """Lo que el reglamento exige al estado antes de resolver nada (E3). La forma de los datos ya
    la comprueban HeroState y FoeState al construirse; aquí, lo que depende de `rules`."""
    if hero.level > rules.max_level:
        raise StateError(f'Nivel {hero.level} por encima del máximo ({rules.max_level})')
    if hero.level < rules.max_level and hero.xp >= xp_to_next_level(hero.level, rules):
        raise StateError(f'Los PX ({hero.xp}) ya alcanzan el nivel siguiente: el héroe tendría que haber subido')
    if len({f.ref for f in foes}) != len(tuple(foes)):
        raise StateError('Dos enemigos con la misma referencia')


# Campos que exige y que admite cada acción (además de `action`).
_FIELDS = {
    'converse': (frozenset(), frozenset()),
    'rest': (frozenset(), frozenset()),
    'flee': (frozenset(), frozenset()),
    'skill_check': (frozenset({'skill'}), frozenset({'skill', 'difficulty'})),
    'attack': (frozenset({'target_id'}), frozenset({'target_id'})),
    'clarify': (frozenset({'clarification'}), frozenset({'clarification'})),
    STABILIZE: (frozenset(), frozenset()),
    'move': (frozenset({'place_id'}), frozenset({'place_id'})),
    'buy': (frozenset({'item_id', 'shop_id'}), frozenset({'item_id', 'shop_id', 'quantity'})),
    'sell': (frozenset({'item_id', 'shop_id'}), frozenset({'item_id', 'shop_id', 'quantity'})),
    'equip': (frozenset({'item_id'}), frozenset({'item_id'})),
    'unequip': (frozenset({'item_id'}), frozenset({'item_id'})),
}
_OPTIONAL = ('skill', 'difficulty', 'target_id', 'clarification', 'place_id', 'item_id', 'shop_id', 'quantity')


def _text(value, field: str, max_len: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise IntentError(f'{field} debe ser un texto no vacío')
    if len(value) > max_len:
        raise IntentError(f'{field} supera {max_len} caracteres')
    return value.strip()


@dataclass(frozen=True)
class Intent:
    """Intención ya validada: no se puede construir una que no cumpla el esquema.

    Así `resolve_intent` nunca recibe datos que le hagan fallar con errores de Python. Aquí solo
    se comprueba la forma; lo que depende del reglamento (la dificultad normal y el tope de
    unidades) lo aplican `validate_intent` y `resolve_intent` con el que reciben (E7). Una
    prueba sin dificultad usa la normal del reglamento.
    """

    action: str
    skill: str | None = None
    difficulty: int | None = None
    target_id: str | None = None
    clarification: str | None = None
    place_id: str | None = None   # moverse: adónde
    item_id: str | None = None    # comprar, vender, equipar: qué objeto
    shop_id: str | None = None    # comprar, vender: con qué comerciante (lo usa la aplicación)
    quantity: int | None = None   # comprar, vender: cuántas unidades (1 si no se dice)

    def __post_init__(self):
        if not isinstance(self.action, str) or self.action not in _FIELDS:
            raise IntentError(f'Acción desconocida: {self.action!r}')
        needed, allowed = _FIELDS[self.action]
        given = {k for k in _OPTIONAL if getattr(self, k) is not None}
        if not needed <= given:
            raise IntentError(f'{self.action} requiere {sorted(needed - given)}')
        if given - allowed:
            raise IntentError(f'{self.action} no admite {sorted(given - allowed)}')

        if self.action == 'skill_check':
            if not isinstance(self.skill, str) or self.skill not in SKILLS:
                raise IntentError(f'Habilidad desconocida: {self.skill!r}')
            # type() y no isinstance(): ni True ni 15.0 son una dificultad.
            if self.difficulty is not None and (type(self.difficulty) is not int
                                                or self.difficulty not in VALID_DIFFICULTIES):
                raise IntentError(f'Dificultad no válida: {self.difficulty!r}')
        elif self.action == 'attack':
            object.__setattr__(self, 'target_id', _text(self.target_id, 'target_id', MAX_ID_LEN))
        elif self.action == 'clarify':
            object.__setattr__(self, 'clarification',
                               _text(self.clarification, 'clarification', MAX_CLARIFICATION_LEN))
        for name in ('place_id', 'item_id', 'shop_id'):
            if name in needed:
                object.__setattr__(self, name, _text(getattr(self, name), name, MAX_ID_LEN))
        if self.action in ('buy', 'sell'):
            quantity = 1 if self.quantity is None else self.quantity
            if type(quantity) is not int or quantity < 1:
                raise IntentError(f'Cantidad no válida: {quantity!r}')
            object.__setattr__(self, 'quantity', quantity)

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


def _within_rules(intent: Intent, rules: Ruleset) -> Intent:
    """Lo que depende del reglamento con que se resuelve (E7): la dificultad normal si la prueba
    no dice otra y el tope de unidades de una compra o una venta."""
    if intent.action == 'skill_check' and intent.difficulty is None:
        return replace(intent, difficulty=rules.default_difficulty)
    if intent.quantity is not None and intent.quantity > rules.max_quantity:
        raise IntentError(f'Cantidad no válida: {intent.quantity} (de 1 a {rules.max_quantity})')
    return intent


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
    money: int | None = None           # dinero tras la acción, en cobre (None = sin cambios)
    items: tuple[Carried, ...] | None = None  # objetos que lleva tras la acción (None = sin cambios)
    loadout: Loadout | None = None     # equipo puesto tras la acción (None = sin cambios)
    place: str | None = None           # lugar al que ha ido (None = sigue donde estaba)
    bought: tuple[tuple[str, int], ...] = ()  # (oferta, unidades) que salen de las existencias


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

    Éxito: recobra el sentido con `stabilized_hp` PV (1). Fallo: pierde `bleed_per_failure` (1; a −10
    muere). Los enemigos no
    actúan mientras tanto. DECISIÓN DE DISEÑO: el manual no define estabilizar (ver
    docs/reglas_aventuras_epicas.md).
    """
    event = _check_event(dice, hero, STABILIZE_SKILL, rules.stabilize_dc, rules)
    hp = rules.stabilized_hp if event['success'] else max(hero.hp - rules.bleed_per_failure, rules.hero_dies_at)
    events = [{'type': 'stabilized' if event['success'] else 'bleeding', 'roll': event['roll'],
               'difficulty': event['difficulty'], 'bonus': event['bonus'], 'hp_after': hp}]
    if hp <= rules.hero_dies_at:
        events.append({'type': 'hero_dead', 'target': hero.name})
    progress = HeroProgress(hero.level, hero.xp, hp, hero.max_hp)
    return TurnOutcome(progress, foes, (), (), tuple(events), state_changed=True,
                       hero_initiative=hero.initiative, elapsed_seconds=rules.round_seconds)


def _nothing(dice, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent, rules: Ruleset,
             world: Surroundings) -> TurnOutcome:
    """Conversar o pedir una aclaración: sin efecto mecánico y sin gastar tiempo, ni en combate."""
    return TurnOutcome(hero.progress, foes, (), (), (), state_changed=False, hero_initiative=hero.initiative)


def _rest(dice, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent, rules: Ruleset,
          world: Surroundings) -> TurnOutcome:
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
                 rules: Ruleset, world: Surroundings) -> TurnOutcome:
    if not standing(foes):
        event = _check_event(dice, hero, intent.skill, intent.difficulty, rules)
        return TurnOutcome(hero.progress, foes, (), (), (event,), state_changed=True,
                           elapsed_seconds=rules.skill_check_seconds)

    def act(hero_c, current):  # en combate, la prueba gasta la ronda del héroe
        return hero_c, current, [_check_event(dice, hero, intent.skill, intent.difficulty, rules)]

    return _after_round(dice, hero, run_round(dice, hero, foes, act, rules), rules)


def _attack(dice: DiceRoller, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent,
            rules: Ruleset, world: Surroundings) -> TurnOutcome:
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
          rules: Ruleset, world: Surroundings) -> TurnOutcome:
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


# ------------------------------------------------------------ Acciones del mundo
def _calm(foes: tuple[FoeState, ...]) -> None:
    """Moverse, comerciar o cambiarse de equipo no se puede en mitad de un combate."""
    if standing(foes):
        raise ActionError('No puedes hacer eso con enemigos cerca', 'foes_near')


def _carried(hero: HeroState, ref: str) -> Carried:
    item = next((i for i in hero.items if i.ref == ref), None)
    if item is None:
        raise ActionError(f'No llevas «{ref}»', 'not_carried', item=ref)
    return item


def _with_added(items: tuple[Carried, ...], ref: str, spec: ItemSpec, quantity: int) -> tuple[Carried, ...]:
    if any(i.ref == ref for i in items):
        return tuple(replace(i, quantity=i.quantity + quantity) if i.ref == ref else i for i in items)
    return (*items, Carried(ref, spec, quantity))


def _with_removed(items: tuple[Carried, ...], ref: str, quantity: int) -> tuple[Carried, ...]:
    return tuple(replace(i, quantity=i.quantity - quantity) if i.ref == ref else i
                 for i in items if i.ref != ref or i.quantity > quantity)


def _move(dice, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent, rules: Ruleset,
          world: Surroundings) -> TurnOutcome:
    """Ir a otro lugar por un camino que sale de aquí: pasa el tiempo del camino."""
    _calm(foes)
    exit_ = next((e for e in world.exits if e.ref == intent.place_id), None)
    if exit_ is None:
        raise ActionError(f'No se puede ir a «{intent.place_id}» desde aquí', 'no_exit', place=intent.place_id)
    event = {'type': 'move', 'place': exit_.ref, 'minutes': exit_.minutes}
    return TurnOutcome(hero.progress, foes, (), (), (event,), state_changed=True, place=exit_.ref,
                       elapsed_seconds=exit_.minutes * 60)


def _buy(dice, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent, rules: Ruleset,
         world: Surroundings) -> TurnOutcome:
    _calm(foes)
    offer = next((o for o in world.offers if o.ref == intent.item_id), None)
    if offer is None:
        raise ActionError(f'Aquí no venden «{intent.item_id}»', 'not_for_sale', item=intent.item_id)
    quantity = intent.quantity
    if offer.stock is not None and quantity > offer.stock:
        raise ActionError(f'Solo quedan {offer.stock}', 'out_of_stock', item=offer.ref, stock=offer.stock)
    cost = buy_price(offer.price, offer.spec.value, rules) * quantity
    if cost > hero.money:
        raise ActionError('No tienes dinero suficiente', 'not_enough_money', cost=cost, money=hero.money)
    event = {'type': 'buy', 'item': offer.ref, 'quantity': quantity, 'cost': cost}
    return TurnOutcome(hero.progress, foes, (), (), (event,), state_changed=True, money=hero.money - cost,
                       items=_with_added(hero.items, offer.ref, offer.spec, quantity),
                       bought=((offer.ref, quantity),), elapsed_seconds=rules.trade_seconds)


def _sell(dice, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent, rules: Ruleset,
          world: Surroundings) -> TurnOutcome:
    """Vender al comerciante: paga `rules.sell_percent` del valor del objeto, no su precio de venta."""
    _calm(foes)
    if not world.buys:
        raise ActionError('Aquí nadie compra objetos', 'no_buyer')
    item = _carried(hero, intent.item_id)
    quantity = intent.quantity
    if quantity > item.quantity:
        raise ActionError(f'Solo llevas {item.quantity}', 'not_enough_items', item=item.ref, quantity=item.quantity)
    if item.equipped and quantity == item.quantity:
        raise ActionError('Quítatelo antes de venderlo', 'sell_equipped', item=item.ref)
    gain = sell_price(item.spec.value, rules) * quantity
    event = {'type': 'sell', 'item': item.ref, 'quantity': quantity, 'gain': gain}
    return TurnOutcome(hero.progress, foes, (), (), (event,), state_changed=True, money=hero.money + gain,
                       items=_with_removed(hero.items, item.ref, quantity), elapsed_seconds=rules.trade_seconds)


def _equip(dice, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent, rules: Ruleset,
           world: Surroundings) -> TurnOutcome:
    """Ponerse un arma, una armadura o un escudo: sustituye lo que hubiera en ese hueco."""
    _calm(foes)
    item = _carried(hero, intent.item_id)
    slot = item.spec.slot
    if slot is None:
        raise ActionError(f'«{item.ref}» no se puede equipar', 'not_equippable', item=item.ref)
    if item.equipped:
        raise ActionError(f'Ya llevas puesto «{item.ref}»', 'already_equipped', item=item.ref)
    worn = {'armor': hero.loadout.armor, 'shield': hero.loadout.shield, 'weapon': hero.loadout.weapon,
            slot: item.spec.base}
    cls = CLASSES[hero.class_key]
    allowed = {'armor': cls.armors, 'shield': cls.shields}
    if slot in allowed and worn[slot] not in allowed[slot]:
        raise ActionError(f'Un {cls.name.lower()} no puede llevar «{item.ref}»', 'class_cannot_use',
                          item=item.ref, hero_class=cls.name)
    if slot in ('weapon', 'shield') and worn['shield'] is not None and WEAPONS[worn['weapon'] or UNARMED].two_handed:
        # El consejo dice qué quitarse: lo que ya estaba puesto, no lo que se intenta poner.
        if slot == 'weapon':
            raise ActionError('Un arma a dos manos no se combina con escudo', 'two_handed_shield')
        raise ActionError('Con un arma a dos manos no queda mano para el escudo', 'shield_two_handed')
    items = tuple(replace(i, equipped=i.ref == item.ref or (i.equipped and i.spec.slot != slot))
                  for i in hero.items)
    event = {'type': 'equip', 'item': item.ref, 'slot': slot}
    return TurnOutcome(hero.progress, foes, (), (), (event,), state_changed=True, items=items,
                       loadout=Loadout(**worn), elapsed_seconds=rules.equip_seconds)


def _unequip(dice, hero: HeroState, foes: tuple[FoeState, ...], intent: Intent, rules: Ruleset,
             world: Surroundings) -> TurnOutcome:
    _calm(foes)
    item = _carried(hero, intent.item_id)
    if not item.equipped:
        raise ActionError(f'No llevas puesto «{item.ref}»', 'not_equipped', item=item.ref)
    loadout = replace(hero.loadout, **{item.spec.slot: None})
    items = tuple(replace(i, equipped=False) if i.ref == item.ref else i for i in hero.items)
    event = {'type': 'unequip', 'item': item.ref, 'slot': item.spec.slot}
    return TurnOutcome(hero.progress, foes, (), (), (event,), state_changed=True, items=items,
                       loadout=loadout, elapsed_seconds=rules.equip_seconds)


# Tabla explícita: una acción sin entrada aquí se rechaza, nunca se resuelve como otra.
_HANDLERS = {
    'converse': _nothing,
    'clarify': _nothing,
    'rest': _rest,
    'skill_check': _skill_check,
    'attack': _attack,
    'flee': _flee,
    'move': _move,
    'buy': _buy,
    'sell': _sell,
    'equip': _equip,
    'unequip': _unequip,
}


def resolve_intent(
    dice: DiceRoller, hero: HeroState, foes: Sequence[FoeState], intent: Intent, rules: Ruleset = AE_RULESET,
    world: Surroundings | None = None,
) -> TurnOutcome:
    """Resuelve una intención validada. Ante una entrada inválida solo lanza EngineError.

    `world` es el sitio donde está el héroe; sin él no hay caminos ni comerciantes.
    """
    if not isinstance(intent, Intent):
        raise IntentError('Se esperaba una intención validada (Intent)')
    intent = _within_rules(intent, rules)
    world = Surroundings() if world is None else world
    if not isinstance(world, Surroundings):
        raise IntentError('world debe ser un Surroundings')
    foes = tuple(foes)
    check_state(hero, foes, rules)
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
    return handler(dice, hero, foes, intent, rules, world)
