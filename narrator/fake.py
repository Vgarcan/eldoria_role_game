"""Maestro de Juego falso: reglas por palabras clave. Determinista; sin red ni modelo.

Sirve para pruebas y para desarrollar sin Ollama. No pretende ser bueno narrando: cuenta los
hechos tal cual y, si no los hay, dónde está el héroe (la escena). Entiende palabras clave en
español y en inglés; responde en el idioma del jugador.
"""
from __future__ import annotations

import re
import unicodedata

from .base import InterpretContext, NarrationContext, SceneContext
from .facts import event_lines

_ATTACK = ('ataco', 'atacar', 'atac', 'golpe', 'lucho', 'pelear', 'peleo', 'mato', 'matar', 'disparo',
           'attack', 'hit', 'strike', 'fight', 'kill', 'shoot', 'stab', 'slash')
_FLEE = ('huyo', 'huir', 'huimos', 'escapo', 'escapar', 'retirada', 'retiro', 'flee', 'escape', 'retreat')
_REST = ('descanso', 'descansar', 'duermo', 'dormir', 'acampo', 'acampar', 'reposo', 'reposar',
         'rest', 'sleep', 'camp')
_SKILL_WORDS = {
    'sigilo': ('sigilo', 'sigilosamente', 'escondo', 'esconder', 'acecho', 'sneak', 'hide', 'stealthily'),
    'buscar': ('busco', 'buscar', 'investigo', 'investigar', 'registro', 'examino', 'examinar',
               'search', 'investigate', 'examine'),
    'rastrear': ('rastro', 'rastrear', 'rastreo', 'huellas', 'track', 'tracks', 'footprints', 'trail'),
    'escalar': ('escalo', 'escalar', 'trepo', 'trepar', 'climb'),
    'nadar': ('nado', 'nadar', 'swim'),
    'atletismo': ('salto', 'saltar', 'corro', 'correr', 'jump', 'run'),
    'advertir_notar': ('escucho', 'escuchar', 'vigilo', 'observo', 'observar', 'listen', 'watch', 'observe', 'notice'),
    'trampas_cerraduras': ('cerradura', 'trampa', 'forzar', 'lock', 'trap'),
}
_TEXTS = {
    'es': {
        'what': '¿Qué quieres hacer?', 'nobody': 'No hay nadie a quien atacar.',
        'whom': '¿A quién quieres atacar?', 'nothing': '{who} lo piensa y no ocurre nada que cambie la situación.',
        'here': '{who} está en {place}.', 'exits': 'Desde aquí se puede ir a {places}.', 'and': ' y ',
    },
    'en': {
        'what': 'What do you want to do?', 'nobody': 'There is no one to attack.',
        'whom': 'Who do you want to attack?', 'nothing': '{who} thinks it over, and nothing changes the situation.',
        'here': '{who} is at {place}.', 'exits': 'From here the way leads to {places}.', 'and': ' and ',
    },
}


def _norm(text: str) -> str:
    plain = unicodedata.normalize('NFD', text.lower())
    return ''.join(c for c in plain if unicodedata.category(c) != 'Mn')


def _words(text: str) -> set[str]:
    return set(re.findall(r'\w+', _norm(text)))


def _t(language: str) -> dict:
    return _TEXTS.get(language, _TEXTS['es'])


def _listed(names, t: dict) -> str:
    """«A, B y C» / «A, B and C»."""
    names = list(names)
    return ', '.join(names[:-1]) + t['and'] + names[-1] if len(names) > 1 else ''.join(names)


def _where(who: str, scene: SceneContext, t: dict) -> str:
    """Dónde está el héroe, con lo que escribió el autor del lugar y adónde se puede ir. Vacío si
    la partida aún no tiene lugar."""
    if not scene.place:
        return ''
    parts = [t['here'].format(who=who, place=scene.place), scene.description]
    if scene.exits:
        parts.append(t['exits'].format(places=_listed(scene.exits, t)))
    return ' '.join(part for part in parts if part)


class FakeGameMaster:
    def interpret(self, context: InterpretContext, text: str) -> dict:
        t = _t(context.language)
        words = _words(text)
        if not words:
            return {'action': 'clarify', 'clarification': t['what']}

        if words & set(_FLEE) or 'run away' in _norm(text):
            return {'action': 'flee'}  # si no hay combate, el motor lo rechaza

        if words & set(_ATTACK):
            if not context.foes:
                return {'action': 'clarify', 'clarification': t['nobody']}
            # Por referencia (lobo_2) o por el nombre que ve el jugador, con su número si hay varios
            # iguales («lobo 2», «wolf 2»): todas sus palabras tienen que estar en el texto.
            by_ref = [f for f in context.foes if _norm(f.ref) in words]
            if len(by_ref) == 1:
                return {'action': 'attack', 'target_id': by_ref[0].ref}
            named = [f for f in context.foes if _words(f.name) <= words]
            if len(named) == 1:
                return {'action': 'attack', 'target_id': named[0].ref}
            if len(context.foes) == 1:
                return {'action': 'attack', 'target_id': context.foes[0].ref}
            return {'action': 'clarify', 'clarification': t['whom']}

        if words & set(_REST):
            return {'action': 'rest'}

        available = {key for key, _ in context.skills}
        for skill, keywords in _SKILL_WORDS.items():
            if skill in available and words & set(keywords):
                return {'action': 'skill_check', 'skill': skill, 'difficulty': 15}
        return {'action': 'converse'}

    def narrate(self, context: NarrationContext) -> str:
        who = context.hero_name
        action = context.intent.get('action')
        if action == 'clarify':
            return context.intent['clarification']
        if action == 'converse' or not context.events:
            t = _t(context.language)
            return _where(who, context.scene, t) or t['nothing'].format(who=who)
        return ' '.join(event_lines(who, context.events, context.language))
