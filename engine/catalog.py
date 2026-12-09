"""Datos de «Aventuras Épicas» (Trukulo), publicado bajo OGL 1.0a.

Solo datos, sin lógica. Fuente: manual AE_Manual.pdf. Los puntos donde el
manual es ambiguo están marcados con «AMBIGUO» y recogidos en
docs/reglas_aventuras_epicas.md.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from .dice import DiceSpec

ATTRIBUTE_KEYS = ('fue', 'des', 'men')


# --------------------------------------------------------------- Habilidades
@dataclass(frozen=True)
class SkillDef:
    key: str
    name: str
    attribute: str  # 'des' o 'men'


SKILLS = {s.key: s for s in (
    SkillDef('advertir_notar', 'Advertir/Notar', 'men'),
    SkillDef('atletismo', 'Atletismo', 'des'),
    SkillDef('fauna', 'Fauna', 'men'),
    SkillDef('buscar', 'Buscar', 'men'),
    SkillDef('cabalgar', 'Cabalgar', 'des'),
    SkillDef('callejeo', 'Callejeo', 'men'),
    SkillDef('comerciar', 'Comerciar', 'men'),
    SkillDef('escalar', 'Escalar', 'des'),
    SkillDef('etiqueta', 'Etiqueta', 'men'),
    SkillDef('disfraz', 'Disfraz', 'men'),
    SkillDef('leyes', 'Leyes', 'men'),
    SkillDef('musica', 'Música', 'des'),
    SkillDef('navegar', 'Navegar', 'men'),
    SkillDef('nadar', 'Nadar', 'des'),
    SkillDef('ocultismo', 'Ocultismo', 'men'),
    SkillDef('rastrear', 'Rastrear', 'men'),
    SkillDef('religion', 'Religión', 'men'),
    SkillDef('robar_bolsillos', 'Robar bolsillos', 'des'),
    SkillDef('rumores', 'Rumores', 'men'),
    SkillDef('sanacion_hierbas', 'Sanación/Hierbas', 'men'),
    SkillDef('sigilo', 'Sigilo', 'des'),
    SkillDef('supervivencia_cazar', 'Supervivencia/Cazar', 'des'),
    SkillDef('tradicion_historia', 'Tradición/Historia', 'men'),
    SkillDef('trampas_cerraduras', 'Trampas/Cerraduras', 'des'),
)}
# AMBIGUO: la hoja de personaje incluye «Prestidigitación (DES)» y omite «Leyes»;
# el manual lista Leyes y no Prestidigitación. Se sigue el manual.


# ------------------------------------------------------------------- Equipo
@dataclass(frozen=True)
class ArmorDef:
    key: str
    name: str
    cost: int  # monedas de oro (mo)
    ac_bonus: int


@dataclass(frozen=True)
class ShieldDef:
    key: str
    name: str
    cost: int
    ac_bonus: int


@dataclass(frozen=True)
class WeaponDef:
    key: str
    name: str
    cost: int | None  # mo; None = sin precio en el manual
    damage: DiceSpec
    light: bool = False       # dagas y espadas cortas
    two_handed: bool = False
    ranged: bool = False


ARMORS = {a.key: a for a in (
    ArmorDef('tela', 'Tela', 1, 1),
    ArmorDef('cuero', 'Cuero', 10, 3),
    ArmorDef('malla', 'Malla', 100, 5),
    ArmorDef('placas', 'Placas', 150, 7),
)}

SHIELDS = {s.key: s for s in (
    ShieldDef('pequeno', 'Pequeño', 10, 1),
    ShieldDef('mediano', 'Mediano', 20, 2),
    ShieldDef('grande', 'Grande', 30, 3),
)}

_D = DiceSpec.parse
WEAPONS = {w.key: w for w in (
    WeaponDef('pelea', 'Pelea', None, _D('1d4')),
    WeaponDef('daga', 'Daga', 2, _D('1d6'), light=True),
    # AMBIGUO: el manual da el precio del bastón como «1 mp» (¿moneda de plata?).
    WeaponDef('baston', 'Bastón', None, _D('1d6')),
    WeaponDef('espada_corta', 'Espada corta', 10, _D('1d8'), light=True),
    WeaponDef('espada_larga', 'Espada larga', 15, _D('1d10')),
    WeaponDef('mandoble', 'Mandoble', 50, _D('1d12'), two_handed=True),
    WeaponDef('dardo', 'Dardo', 1, _D('1d4'), ranged=True),
    WeaponDef('arco_corto', 'Arco corto', 15, _D('1d6'), ranged=True),
    WeaponDef('arco_largo', 'Arco largo', 30, _D('1d8'), ranged=True),
    WeaponDef('ballesta_ligera', 'Ballesta ligera', 35, _D('1d8'), ranged=True),
    WeaponDef('ballesta', 'Ballesta', 50, _D('1d10'), ranged=True),
    WeaponDef('maza', 'Maza', 12, _D('1d10')),
    WeaponDef('lanza', 'Lanza', 6, _D('1d8')),
    WeaponDef('mangual', 'Mangual', 5, _D('1d8')),
    WeaponDef('hacha_1_mano', 'Hacha 1 mano', 15, _D('1d8')),
    WeaponDef('hacha_2_manos', 'Hacha 2 manos', 50, _D('1d12'), two_handed=True),
)}
# AMBIGUO: el manual no indica qué armas son «a 2 manos» salvo por el nombre.
# Se marcan solo Mandoble y Hacha 2 manos.


# -------------------------------------------------------------------- Razas
@dataclass(frozen=True)
class RaceDef:
    key: str
    name: str
    bonus_text: str = ''   # resumen mecánico del modificador racial (sin trasfondo)


RACES = {r.key: r for r in (
    RaceDef('humano', 'Humano', '+1 a dos atributos distintos, a elegir'),
    RaceDef('elfo', 'Elfo', '+2 a Mente o a Destreza, a elegir'),
    RaceDef('enano', 'Enano', '+2 a Fuerza'),
    RaceDef('mediano', 'Mediano', '+2 a Destreza'),
    RaceDef('gnomo', 'Gnomo', '+1 a Destreza y +1 a Mente'),
    RaceDef('semielfo', 'Semielfo', '+1 a Destreza y +1 a otro atributo, a elegir'),
)}


# ------------------------------------------------------------------- Clases
@dataclass(frozen=True)
class ClassDef:
    key: str
    name: str
    armors: frozenset[str]
    shields: frozenset[str]
    skill_bonuses: Mapping[str, int] = field(default_factory=dict)
    spellcasting: str | None = None        # 'arcane' | 'divine'
    light_weapon_uses_dex: bool = False    # ataca con DES con dagas/espadas cortas
    two_weapon_penalty: int | None = None  # None = no puede usar dos armas
    # Orden de atributos para repartir las tres tiradas (mayor primero). DECISIÓN DE
    # DISEÑO (el manual deja asignar «a gusto»): reparto automático por clase.
    attribute_order: tuple[str, ...] = ('fue', 'des', 'men')

    def __post_init__(self):
        # Solo lectura: el catálogo se comparte en todo el proceso.
        object.__setattr__(self, 'skill_bonuses', MappingProxyType(dict(self.skill_bonuses)))


_ALL_ARMOR = frozenset(ARMORS)
_ALL_SHIELDS = frozenset(SHIELDS)

CLASSES = {c.key: c for c in (
    ClassDef('guerrero', 'Guerrero', _ALL_ARMOR, _ALL_SHIELDS,
             light_weapon_uses_dex=True, two_weapon_penalty=-2,
             attribute_order=('fue', 'des', 'men')),
    # AMBIGUO: pícaros y magos «solo pueden llevar armadura de…»; no se menciona
    # el escudo. Se asume que NO pueden usar escudo.
    ClassDef('picaro', 'Pícaro', frozenset({'tela', 'cuero'}), frozenset(),
             skill_bonuses={'trampas_cerraduras': 2},
             light_weapon_uses_dex=True, two_weapon_penalty=0,
             attribute_order=('des', 'fue', 'men')),
    ClassDef('mago', 'Mago', frozenset({'tela'}), frozenset(),
             skill_bonuses={'ocultismo': 2}, spellcasting='arcane',
             attribute_order=('men', 'des', 'fue')),
    ClassDef('clerigo', 'Clérigo', frozenset({'tela', 'cuero', 'malla'}),
             frozenset({'pequeno', 'mediano'}),
             skill_bonuses={'sanacion_hierbas': 2}, spellcasting='divine',
             attribute_order=('men', 'fue', 'des')),
    ClassDef('explorador', 'Explorador', frozenset({'tela', 'cuero', 'malla'}),
             frozenset({'pequeno', 'mediano'}),
             skill_bonuses={'rastrear': 2},
             light_weapon_uses_dex=True, two_weapon_penalty=-2,
             attribute_order=('des', 'fue', 'men')),
)}
# No incluidas aún (apéndice, opcionales): Bárbaro, Inmortal, Golem, Semiorco.


# ----------------------------------------------------------- Equipo inicial
@dataclass(frozen=True)
class StarterKit:
    armor: str | None
    shield: str | None
    weapon: str


# Lo que cada clase lleva PUESTO al empezar, sacado de su pack de inicio (abajo). El de
# guerrero da CA 18 con DES +1, como el «Pack Guerrero 1».
STARTER_KITS = {
    'guerrero': StarterKit('malla', 'mediano', 'espada_larga'),
    'picaro': StarterKit('cuero', None, 'daga'),
    'mago': StarterKit('tela', None, 'baston'),
    'clerigo': StarterKit('malla', 'mediano', 'maza'),
    'explorador': StarterKit('cuero', None, 'arco_largo'),
}

# Packs de inicio del manual: todo lo que el héroe lleva al empezar, como (objeto, unidades).
# Los objetos se nombran por su clave en el catálogo de objetos de la aplicación (world.Item),
# que es contenido: allí están su nombre, su imagen y su precio. Además, 2d10 mo
# (Ruleset.starting_gold).
# DECISIÓN DE DISEÑO: el guerrero y el explorador tienen dos packs; se usa el primero.
# La «túnica» del mago es la armadura de tela (CA +1).
COMMON_PACK = (('mochila', 1), ('manta', 1), ('antorcha', 3), ('yesca_pedernal', 1), ('cuerda', 1),
               ('cantimplora', 1), ('raciones', 5))
STARTER_PACKS = {
    'guerrero': (('espada_larga', 1), ('armadura_malla', 1), ('escudo_mediano', 1)),
    'picaro': (('daga', 3), ('espada_corta', 1), ('armadura_cuero', 1), ('ganzuas', 1), ('garfio', 1)),
    'mago': (('baston', 1), ('armadura_tela', 1), ('ballesta_ligera', 1)),
    'clerigo': (('maza', 1), ('armadura_malla', 1), ('escudo_mediano', 1)),
    'explorador': (('arco_largo', 1), ('espada_larga', 1), ('escudo_pequeno', 1), ('armadura_cuero', 1)),
}
