"""Frases de hechos confirmados (en español o en inglés) a partir de los eventos del motor.

No depende de Django: el idioma llega como parámetro ('es' | 'en'; otro valor = español).
Los nombres de los eventos deben llegar ya en el idioma del jugador (lo hace game.services).
"""
from __future__ import annotations

import re

from engine.economy import coins

_NUMBER = re.compile(r'\d+')

_TEXTS = {
    'es': {
        'check': '{who} lo intenta ({roll} contra {difficulty}) y {result}.',
        'check_ok': 'lo consigue', 'check_fail': 'no lo consigue',
        'attack': '{attacker} ataca a {target} ({roll} contra CA {ac})',
        'miss': '{head} y falla.', 'hit': '{head} e impacta.{crit} Causa {damage} de daño.',
        'crit': ' ¡Golpe crítico!',
        'foe_defeated': '{target} cae derrotado.',
        'xp': 'Ganas {amount} puntos de experiencia.',
        'level_up': '¡Subes al nivel {level}! (+{hp_gained} salud máxima)',
        'stabilized': ('{who} lucha por mantenerse con vida ({roll} contra {difficulty}), '
                       'se estabiliza y recobra el sentido con {hp_after} de salud.'),
        'bleeding': ('{who} intenta mantenerse con vida ({roll} contra {difficulty}) y no lo logra: '
                     'pierde 1 de salud y sigue moribundo.'),
        'rest': '{who} descansa y recupera {hp_restored} de salud y {mp_restored} de maná.',
        'hero_down': '{target} cae inconsciente y moribundo.',
        'hero_dead': '{target} ha muerto.',
        'initiative': 'Se tira la iniciativa. Orden de combate: {order}.',
        'flee_ok': '{who} intenta huir ({roll} contra {difficulty}) y logra escapar.',
        'flee_fail': '{who} intenta huir ({roll} contra {difficulty}), pero no lo consigue.',
        'move': '{who} va a {place} ({duration}).',
        'buy': '{who} compra {item}{times} por {money}.',
        'sell': '{who} vende {item}{times} por {money}.',
        'equip_weapon': '{who} empuña {item}.', 'equip_armor': '{who} se pone {item}.',
        'equip_shield': '{who} embraza {item}.',
        'unequip_weapon': '{who} guarda {item}.', 'unequip_armor': '{who} se quita {item}.',
        'unequip_shield': '{who} se cuelga {item} a la espalda.',
        'coins': ('mo', 'mp', 'mc'), 'nothing': 'nada', 'hours': '{h} h', 'minutes': '{m} min',
    },
    'en': {
        'check': '{who} tries ({roll} against {difficulty}) and {result}.',
        'check_ok': 'succeeds', 'check_fail': 'fails',
        'attack': '{attacker} attacks {target} ({roll} against AC {ac})',
        'miss': '{head} and misses.', 'hit': '{head} and hits.{crit} Deals {damage} damage.',
        'crit': ' Critical hit!',
        'foe_defeated': '{target} is defeated.',
        'xp': 'You gain {amount} experience points.',
        'level_up': 'You reach level {level}! (+{hp_gained} max health)',
        'stabilized': ('{who} fights to stay alive ({roll} against {difficulty}), '
                       'stabilizes and regains consciousness with {hp_after} health.'),
        'bleeding': ('{who} tries to stay alive ({roll} against {difficulty}) and fails: '
                     'loses 1 health and is still dying.'),
        'rest': '{who} rests and recovers {hp_restored} health and {mp_restored} mana.',
        'hero_down': '{target} falls unconscious and is dying.',
        'hero_dead': '{target} has died.',
        'initiative': 'Initiative is rolled. Turn order: {order}.',
        'flee_ok': '{who} tries to flee ({roll} against {difficulty}) and gets away.',
        'flee_fail': '{who} tries to flee ({roll} against {difficulty}) but fails.',
        'move': '{who} goes to {place} ({duration}).',
        'buy': '{who} buys {item}{times} for {money}.',
        'sell': '{who} sells {item}{times} for {money}.',
        'equip_weapon': '{who} wields {item}.', 'equip_armor': '{who} puts on {item}.',
        'equip_shield': '{who} takes up {item}.',
        'unequip_weapon': '{who} puts away {item}.', 'unequip_armor': '{who} takes off {item}.',
        'unequip_shield': '{who} slings {item} over their back.',
        'coins': ('gp', 'sp', 'cp'), 'nothing': 'nothing', 'hours': '{h} h', 'minutes': '{m} min',
    },
}


def texts(language: str) -> dict:
    return _TEXTS.get(language, _TEXTS['es'])


def money_text(copper: int, language: str = 'es') -> str:
    """Dinero en monedas: «12 mo 5 mp» / «12 gp 5 sp». Sin dinero: «0 mc»."""
    t = texts(language)
    parts = [f'{n} {unit}' for n, unit in zip(coins(copper), t['coins'], strict=True) if n]
    return ' '.join(parts) or f"0 {t['coins'][2]}"


def duration_text(minutes: int, language: str = 'es') -> str:
    """«45 min», «2 h», «1 h 30 min»."""
    t = texts(language)
    hours, rest = divmod(minutes, 60)
    parts = [t['hours'].format(h=hours)] if hours else []
    if rest or not hours:
        parts.append(t['minutes'].format(m=rest))
    return ' '.join(parts)


def event_line(who: str, e: dict, language: str = 'es') -> str:
    t = texts(language)
    kind = e['type']
    if kind == 'skill_check':
        result = t['check_ok'] if e['success'] else t['check_fail']
        return t['check'].format(who=who, roll=e['roll']['text'], difficulty=e['difficulty'], result=result)
    if kind == 'attack':
        head = t['attack'].format(attacker=e['attacker'], target=e['target'], roll=e['roll']['text'], ac=e['target_ac'])
        if not e['hit']:
            return t['miss'].format(head=head)
        return t['hit'].format(head=head, crit=t['crit'] if e['critical'] else '', damage=e['damage'])
    if kind == 'foe_defeated':
        return t['foe_defeated'].format(target=e['target'])
    if kind == 'xp':
        return t['xp'].format(amount=e['amount'])
    if kind == 'level_up':
        return t['level_up'].format(level=e['level'], hp_gained=e['hp_gained'])
    if kind in ('stabilized', 'bleeding'):
        return t[kind].format(who=who, roll=e['roll']['text'], difficulty=e['difficulty'], hp_after=e.get('hp_after'))
    if kind == 'rest':
        return t['rest'].format(who=who, hp_restored=e['hp_restored'], mp_restored=e['mp_restored'])
    if kind in ('hero_down', 'hero_dead'):
        return t[kind].format(target=e['target'])
    if kind == 'initiative':
        return t['initiative'].format(order=', '.join(f"{a['name']} ({a['total']})" for a in e['order']))
    if kind == 'flee':
        return t['flee_ok' if e['success'] else 'flee_fail'].format(
            who=who, roll=e['roll']['text'], difficulty=e['difficulty'])
    if kind == 'move':
        return t['move'].format(who=who, place=e.get('place_name', e['place']),
                                duration=duration_text(e['minutes'], language))
    if kind in ('buy', 'sell'):
        amount = e['cost'] if kind == 'buy' else e['gain']
        return t[kind].format(who=who, item=e.get('item_name', e['item']),
                              times=f" ×{e['quantity']}" if e['quantity'] > 1 else '',
                              money=money_text(amount, language) if amount else t['nothing'])
    if kind in ('equip', 'unequip'):
        return t[f"{kind}_{e['slot']}"].format(who=who, item=e.get('item_name', e['item']))
    return ''


def event_lines(who: str, events, language: str = 'es') -> list[str]:
    return [line for line in (event_line(who, e, language) for e in events) if line]


def numbers_in(text: str) -> set[int]:
    """Cifras que aparecen en un texto («2d10 (6+5) +4 = 15» → {2, 10, 6, 5, 4, 15})."""
    return {int(n) for n in _NUMBER.findall(text)}


def invented_numbers(narration: str, hero_name: str, events, language: str = 'es', known: str = '') -> set[int]:
    """Cifras de la narración que no están en los hechos confirmados (S7).

    Una tirada, un daño, una recompensa o una salud inventados llevan casi siempre una cifra
    que el motor no ha dado. Las cifras del texto del jugador no cuentan como confirmadas: si
    pide «curarme 20», el 20 no es un hecho. Los números escritos con letras no se comprueban
    (el prompt pide escribirlos con cifras). `known` es lo que da por cierto la escena (lo que
    escribió el autor del lugar, los nombres de los caminos…): sus cifras tampoco son inventadas.
    """
    confirmed = numbers_in(' '.join(event_lines(hero_name, events, language))) | numbers_in(hero_name)
    confirmed |= numbers_in(known)
    return numbers_in(narration) - confirmed


def invented_numbers_in_question(question: str, player_text: str, hero_name: str, foes) -> set[int]:
    """Cifras de una aclaración del intérprete que no salen de lo que escribió el jugador ni de lo
    que ve (B8, S7). Una aclaración solo pregunta: puede repetir lo que dijo el jugador («¿al lobo
    2?»), pero no dar hechos («Encuentras 50 mo, ¿qué haces?»), que solo da el motor."""
    seen = numbers_in(player_text) | numbers_in(hero_name)
    for foe in foes:
        seen |= numbers_in(f'{foe.ref} {foe.name}')
    return numbers_in(question) - seen
