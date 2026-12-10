"""KPI del jugador para su perfil: se calculan a partir de sus partidas y turnos."""
from collections import Counter
from dataclasses import dataclass

from game.models import Campaign, Turn


@dataclass(frozen=True)
class PlayerStats:
    adventures: int = 0
    heroes_alive: int = 0
    heroes_fallen: int = 0
    best_level: int = 0
    turns: int = 0
    foes_defeated: int = 0
    checks: int = 0
    checks_passed: int = 0
    attacks: int = 0
    hits: int = 0
    criticals: int = 0
    times_down: int = 0
    favourite_class: str = ''   # clave del catálogo ('explorador'…), vacía si no hay partidas

    @property
    def check_rate(self) -> int | None:
        return round(100 * self.checks_passed / self.checks) if self.checks else None

    @property
    def hit_rate(self) -> int | None:
        return round(100 * self.hits / self.attacks) if self.attacks else None


def player_stats(user) -> PlayerStats:
    heroes = [c.hero for c in Campaign.objects.filter(owner=user, hero__isnull=False).select_related('hero')]
    if not heroes:
        return PlayerStats()
    counts = Counter()
    turns = (Turn.objects.filter(campaign__owner=user).exclude(status=Turn.Status.REJECTED)
             .values_list('campaign__hero__name', 'events'))
    for hero_name, events in turns.iterator():
        counts['turns'] += 1
        for event in events or ():
            kind = event.get('type')
            if kind == 'skill_check':
                counts['checks'] += 1
                counts['checks_passed'] += bool(event.get('success'))
            elif kind == 'attack' and event.get('attacker') == hero_name:   # no los contraataques
                counts['attacks'] += 1
                counts['hits'] += bool(event.get('hit'))
                counts['criticals'] += bool(event.get('critical'))
            elif kind == 'foe_defeated':
                counts['foes_defeated'] += 1
            elif kind == 'hero_down':
                counts['times_down'] += 1
    classes = Counter(h.hero_class for h in heroes)
    return PlayerStats(
        adventures=len(heroes),
        heroes_alive=sum(not h.is_dead for h in heroes),
        heroes_fallen=sum(h.is_dead for h in heroes),
        best_level=max(h.level for h in heroes),
        favourite_class=classes.most_common(1)[0][0],
        **counts,
    )
