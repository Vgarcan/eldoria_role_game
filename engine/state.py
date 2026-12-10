"""Estado inmutable que el motor recibe como entrada."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType

from .catalog import ARMORS, CLASSES, SHIELDS, WEAPONS
from .character import Attributes, Loadout, combat_profile
from .dice import DiceSpec
from .ruleset import AE_RULESET, Ruleset

HERO_DIES_AT = AE_RULESET.hero_dies_at        # −10: los personajes mueren a −10 PV (manual)
MONSTER_DIES_AT = AE_RULESET.monster_dies_at  # 0. AMBIGUO: el manual solo define la muerte de personajes

# Tipos de objeto. Los tres primeros se equipan, cada uno en su hueco del `Loadout`, y su
# mecánica sale del catálogo del motor (`base`); el resto solo se lleva, se compra y se vende.
ITEM_KINDS = ('weapon', 'armor', 'shield', 'gear', 'consumable', 'treasure')
SLOT_TABLES = {'weapon': WEAPONS, 'armor': ARMORS, 'shield': SHIELDS}


def _money(value, what: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f'{what} debe ser un entero >= 0')
    return value


@dataclass(frozen=True)
class ItemSpec:
    """Qué es un objeto: su tipo, lo que vale (en cobre) y, si se equipa, su clave en el catálogo.

    El nombre, la descripción y la imagen son contenido de la aplicación: al motor no le hacen falta.
    """

    kind: str
    value: int
    base: str | None = None

    def __post_init__(self):
        if self.kind not in ITEM_KINDS:
            raise ValueError(f'Tipo de objeto desconocido: {self.kind!r}')
        _money(self.value, 'value')
        table = SLOT_TABLES.get(self.kind)
        if table is None and self.base is not None:
            raise ValueError(f'Un objeto de tipo {self.kind} no tiene base en el catálogo')
        if table is not None and self.base not in table:
            raise ValueError(f'Base desconocida para {self.kind}: {self.base!r}')

    @property
    def slot(self) -> str | None:
        """Hueco del equipo que ocupa (None = no se equipa)."""
        return self.kind if self.kind in SLOT_TABLES else None


@dataclass(frozen=True)
class Carried:
    """Objeto que lleva el héroe. `ref` es su identificador en el catálogo de objetos.

    Con varias unidades, `equipped` dice que una de ellas está puesta (tres dagas, una en la mano).
    """

    ref: str
    spec: ItemSpec
    quantity: int
    equipped: bool = False

    def __post_init__(self):
        if type(self.quantity) is not int or self.quantity < 1:
            raise ValueError('quantity debe ser un entero >= 1')
        if self.equipped and self.spec.slot is None:
            raise ValueError(f'{self.ref} no se puede llevar puesto')


def loadout_of(items) -> Loadout:
    """Lo que lleva puesto un héroe según sus objetos: la base de cada objeto puesto, en su hueco."""
    return Loadout(**{i.spec.slot: i.spec.base for i in items if i.equipped})


@dataclass(frozen=True)
class Offer:
    """Lo que vende un comerciante: el objeto, su precio de venta y sus existencias (None = sin fin)."""

    ref: str
    spec: ItemSpec
    price: int
    stock: int | None = None

    def __post_init__(self):
        _money(self.price, 'price')
        if self.stock is not None:
            _money(self.stock, 'stock')


@dataclass(frozen=True)
class Exit:
    """Lugar al que se puede ir desde aquí y los minutos de juego que lleva llegar."""

    ref: str
    minutes: int

    def __post_init__(self):
        _money(self.minutes, 'minutes')


@dataclass(frozen=True)
class Surroundings:
    """Lo que el motor necesita saber del sitio donde está el héroe: adónde puede ir y, si está
    tratando con un comerciante, qué vende y si compra."""

    exits: tuple[Exit, ...] = ()
    offers: tuple[Offer, ...] = ()
    buys: bool = False

    def __post_init__(self):
        for name in ('exits', 'offers'):
            values = tuple(getattr(self, name))
            refs = [v.ref for v in values]
            if len(refs) != len(set(refs)):
                raise ValueError(f'Referencias repetidas en {name}')
            object.__setattr__(self, name, values)


@dataclass(frozen=True)
class Combatant:
    """Participante de un combate (héroe o enemigo).

    Los PV pueden ser <= 0. Con 0 o menos queda fuera de combate («inconsciente y
    moribundo»); muere al alcanzar `dies_at`. Para personajes `dies_at` es -10;
    para monstruos se usa 0 (AMBIGUO: el manual solo define la muerte de personajes).
    """

    name: str
    hp: int
    max_hp: int
    armor_class: int
    attack_bonus: int
    damage: DiceSpec
    dies_at: int = HERO_DIES_AT

    def __post_init__(self):
        if self.max_hp < 1:
            raise ValueError('max_hp debe ser >= 1')
        if self.hp > self.max_hp:
            raise ValueError(f'hp no puede superar max_hp ({self.max_hp}); recibido {self.hp}')
        if self.dies_at > 0:
            raise ValueError('dies_at debe ser <= 0')

    @property
    def is_down(self) -> bool:
        """Fuera de combate: PV <= 0."""
        return self.hp <= 0

    @property
    def is_dead(self) -> bool:
        return self.hp <= self.dies_at

    def with_hp(self, hp: int) -> Combatant:
        """Nunca por debajo del umbral de muerte: así el registro y la base de datos coinciden."""
        return replace(self, hp=max(hp, self.dies_at))


@dataclass(frozen=True)
class HeroProgress:
    """Progresión del héroe. `xp` es el progreso dentro del nivel actual."""

    level: int
    xp: int
    hp: int
    max_hp: int

    def __post_init__(self):
        if self.level < 1:
            raise ValueError('level debe ser >= 1')
        if self.xp < 0:
            raise ValueError('xp no puede ser negativa')
        if self.max_hp < 1 or self.hp > self.max_hp:
            raise ValueError('max_hp debe ser >= 1 y hp no puede superarlo')


@dataclass(frozen=True)
class HeroState:
    """Todo lo que el motor necesita saber del héroe para resolver una acción.

    Guarda los datos de origen (atributos, nivel, equipo, PV); la CA, el ataque y el daño los
    deriva el motor (`combatant`), así no pueden desincronizarse del equipo o los atributos.
    `initiative` es su iniciativa en el combate en curso (None = fuera de combate). `money` va en
    monedas de cobre e `items` son los objetos que lleva.

    Lo que tiene puesto lo dicen sus objetos (`loadout_of(items)`): sin `loadout`, el motor lo
    deduce de ellos, y uno que no coincida se rechaza (E2). Sin objetos (`items` vacío), el equipo
    es el de `loadout`: así se prueban las reglas de combate sin inventario.
    """

    name: str
    class_key: str
    level: int
    xp: int
    attrs: Attributes
    skills: Mapping[str, int]
    hp: int
    max_hp: int
    loadout: Loadout | None = None
    mp: int = 0
    max_mp: int = 0
    initiative: int | None = None
    money: int = 0
    items: tuple[Carried, ...] = ()

    def __post_init__(self):
        if self.class_key not in CLASSES:
            raise ValueError(f'Clase desconocida: {self.class_key!r}')
        if self.level < 1:
            raise ValueError('level debe ser >= 1')
        if self.xp < 0:
            raise ValueError('xp no puede ser negativa')
        if self.max_hp < 1 or self.hp > self.max_hp:
            raise ValueError(f'PV fuera de rango: {self.hp}/{self.max_hp}')
        if self.max_mp < 0 or not 0 <= self.mp <= self.max_mp:
            raise ValueError(f'maná fuera de rango: {self.mp}/{self.max_mp}')
        if self.loadout is not None and not isinstance(self.loadout, Loadout):
            raise ValueError('loadout debe ser un Loadout')
        if self.initiative is not None and type(self.initiative) is not int:
            raise ValueError('initiative debe ser un entero o None')
        if any(not isinstance(v, int) or v < 0 for v in self.skills.values()):
            raise ValueError('los niveles de habilidad deben ser enteros >= 0')
        _money(self.money, 'money')
        items = tuple(self.items)
        if any(not isinstance(i, Carried) for i in items):
            raise ValueError('items debe contener objetos Carried')
        if len({i.ref for i in items}) != len(items):
            raise ValueError('Objetos repetidos: cada uno va una vez, con su cantidad')
        worn = [i.spec.slot for i in items if i.equipped]
        if len(worn) != len(set(worn)):
            raise ValueError('Dos objetos puestos en el mismo hueco del equipo')
        if items or self.loadout is None:
            loadout = loadout_of(items)
            if self.loadout is not None and self.loadout != loadout:
                raise ValueError(f'El equipo {self.loadout} no coincide con los objetos puestos ({loadout})')
            object.__setattr__(self, 'loadout', loadout)
        object.__setattr__(self, 'items', items)
        # Copia de solo lectura: cambiar el diccionario original no altera este estado.
        object.__setattr__(self, 'skills', MappingProxyType(dict(self.skills)))

    def combatant_for(self, rules: Ruleset = AE_RULESET) -> Combatant:
        """El héroe como participante de combate, con CA y ataque calculados por el motor."""
        profile = combat_profile(self.class_key, self.attrs, self.level, self.loadout, rules)
        return Combatant(
            name=self.name, hp=self.hp, max_hp=self.max_hp, armor_class=profile.armor_class,
            attack_bonus=profile.attack.attack_bonus, damage=profile.attack.damage, dies_at=rules.hero_dies_at,
        )

    @property
    def combatant(self) -> Combatant:
        return self.combatant_for(AE_RULESET)

    @property
    def progress(self) -> HeroProgress:
        return HeroProgress(self.level, self.xp, self.hp, self.max_hp)


@dataclass(frozen=True)
class FoeState:
    """Enemigo presente en la escena. `ref` es el identificador visible para el intérprete.

    `initiative` es su iniciativa en el combate en curso (None = aún no la ha tirado).
    """

    ref: str
    combatant: Combatant
    xp_reward: int
    initiative_bonus: int = 0
    initiative: int | None = None

    def __post_init__(self):
        if self.initiative is not None and type(self.initiative) is not int:
            raise ValueError('initiative debe ser un entero o None')

    @classmethod
    def monster(cls, ref: str, *, name: str, hp: int, max_hp: int, armor_class: int, attack_bonus: int,
                damage: DiceSpec, xp_reward: int, initiative_bonus: int = 0, initiative: int | None = None,
                rules: Ruleset = AE_RULESET) -> FoeState:
        """Enemigo con las reglas de los monstruos (mueren a `rules.monster_dies_at`)."""
        combatant = Combatant(name=name, hp=hp, max_hp=max_hp, armor_class=armor_class,
                              attack_bonus=attack_bonus, damage=damage, dies_at=rules.monster_dies_at)
        return cls(ref=ref, combatant=combatant, xp_reward=xp_reward, initiative_bonus=initiative_bonus,
                   initiative=initiative)
