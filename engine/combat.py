"""Combate por rondas (M12): iniciativa, varios enemigos y todos los enemigos actúan.

Una acción del jugador en combate es una ronda. Al empezar el combate se tira la iniciativa
(2d10 + bono de DES el héroe, 2d10 + su bono los monstruos) y se conserva hasta que acaba;
quien se une después la tira al empezar la siguiente ronda. En cada ronda actúa cada
participante en pie por orden de iniciativa: el héroe hace la acción del jugador y cada
enemigo le ataca. El combate acaba cuando no queda ningún enemigo en pie.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from .dice import DiceRoll, DiceRoller
from .rules import AE_RULESET, Ruleset, resolve_attack, roll_initiative
from .state import Combatant, FoeState, HeroState

# Acción del héroe dentro de la ronda: recibe su estado y el de los enemigos en ese momento
# y devuelve (héroe, enemigos, eventos) tras actuar.
HeroAction = Callable[[Combatant, tuple[FoeState, ...]], tuple[Combatant, tuple[FoeState, ...], list[dict]]]


def standing(foes: Sequence[FoeState]) -> tuple[FoeState, ...]:
    """Enemigos en pie (los caídos ni actúan ni se pueden atacar)."""
    return tuple(f for f in foes if not f.combatant.is_down)


def roll_event(roll: DiceRoll) -> dict:
    return {'dice': list(roll.rolls), 'text': roll.describe(), 'total': roll.total}


def attack_event(result, *, attacker_ref: str | None = None, target_ref: str | None = None) -> dict:
    """Ataque con los dados reales. Las refs (None = el héroe) distinguen a dos enemigos iguales."""
    return {
        'type': 'attack',
        'attacker': result.attacker,
        'attacker_ref': attacker_ref,
        'target': result.target_before.name,
        'target_ref': target_ref,
        'roll': roll_event(result.attack_roll),
        'target_ac': result.target_armor_class,
        'critical': result.critical,
        'hit': result.hit,
        'damage_roll': roll_event(result.damage_roll) if result.damage_roll else None,
        'damage': result.damage,
        'target_hp_after': result.target_after.hp,
    }


@dataclass(frozen=True)
class RoundResult:
    hero: Combatant                    # el héroe al acabar la ronda
    foes: tuple[FoeState, ...]         # todos los enemigos, con su iniciativa
    hero_initiative: int | None        # None si el combate ha terminado
    defeated: tuple[str, ...]          # refs de enemigos que estaban en pie y han caído
    events: tuple[dict, ...]


def roll_missing_initiative(
    dice: DiceRoller, hero: HeroState, foes: Sequence[FoeState], rules: Ruleset = AE_RULESET,
) -> tuple[int, tuple[FoeState, ...], dict[str | None, dict]]:
    """Tira la iniciativa de quien aún no la tiene: el héroe al empezar el combate y los
    enemigos en pie que se unen. Devuelve (iniciativa del héroe, enemigos, tiradas hechas
    por actor: None = el héroe, si no la ref del enemigo)."""
    rolled: dict[str | None, dict] = {}
    hero_initiative = hero.initiative
    if hero_initiative is None:
        roll = roll_initiative(dice, hero.attrs.des_bonus, rules)
        hero_initiative = roll.total
        rolled[None] = roll_event(roll)
    result = []
    for foe in foes:
        if foe.initiative is None and not foe.combatant.is_down:
            roll = roll_initiative(dice, foe.initiative_bonus, rules)
            foe = replace(foe, initiative=roll.total)
            rolled[foe.ref] = roll_event(roll)
        result.append(foe)
    return hero_initiative, tuple(result), rolled


def turn_order(hero_initiative: int, foes: Sequence[FoeState]) -> tuple[str | None, ...]:
    """Orden de actuación (None = el héroe; si no, la ref del enemigo): mayor iniciativa primero.

    DECISIÓN DE DISEÑO (el manual no fija el desempate): a igualdad actúa antes el héroe y,
    entre enemigos, el que apareció antes.
    """
    actors = [(-hero_initiative, 0, -1, None)]
    actors += [(-f.initiative, 1, i, f.ref) for i, f in enumerate(foes)
               if f.initiative is not None and not f.combatant.is_down]
    return tuple(actor[3] for actor in sorted(actors))


def run_round(
    dice: DiceRoller, hero: HeroState, foes: Sequence[FoeState], hero_action: HeroAction,
    rules: Ruleset = AE_RULESET,
) -> RoundResult:
    """Una ronda completa por orden de iniciativa.

    Regla propia: si el héroe cae, los enemigos dejan de actuar (no hay paso del tiempo mientras
    está moribundo; ver docs/reglas_aventuras_epicas.md, punto 22).
    """
    hero_initiative, foes, rolled = roll_missing_initiative(dice, hero, foes, rules)
    order = turn_order(hero_initiative, foes)
    events: list[dict] = []
    if rolled:  # empieza el combate o se une alguien: se anuncia el orden completo
        totals = {**{f.ref: f.initiative for f in foes}, None: hero_initiative}
        names = {**{f.ref: f.combatant.name for f in foes}, None: hero.name}
        events.append({'type': 'initiative', 'order': [
            {'name': names[actor], 'ref': actor, 'total': totals[actor], 'roll': rolled.get(actor)}
            for actor in order
        ]})

    hero_c = hero.combatant_for(rules)
    by_ref = {f.ref: f for f in foes}
    in_play = {f.ref for f in standing(foes)}
    for actor in order:
        if hero_c.is_down:
            break
        if actor is None:
            hero_c, after, hero_events = hero_action(hero_c, tuple(by_ref.values()))
            by_ref = {f.ref: f for f in after}
            events += hero_events
            continue
        foe = by_ref[actor]
        if foe.combatant.is_down:  # cayó antes de su turno
            continue
        attack = resolve_attack(dice, foe.combatant, hero_c, rules)
        events.append(attack_event(attack, attacker_ref=foe.ref))
        hero_c = attack.target_after
        if hero_c.is_down:
            events.append({'type': 'hero_dead' if hero_c.is_dead else 'hero_down', 'target': hero.name})

    foes = tuple(by_ref.values())
    defeated = tuple(f.ref for f in foes if f.ref in in_play and f.combatant.is_down)
    if not standing(foes):  # no queda nadie en pie: el combate ha terminado
        hero_initiative = None
    return RoundResult(hero_c, foes, hero_initiative, defeated, tuple(events))
