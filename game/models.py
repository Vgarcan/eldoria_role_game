import logging
from datetime import timedelta
from functools import cached_property

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from engine.actions import check_state
from engine.catalog import ARMORS, CLASSES, RACES, SHIELDS
from engine.character import Attributes, Loadout, combat_profile
from engine.dice import DiceSpec
from engine.rules import AE_RULESET, xp_to_next_level
from engine.state import HERO_DIES_AT, SLOT_TABLES, Carried, Combatant, FoeState, HeroState

logger = logging.getLogger(__name__)

RACE_CHOICES = [(key, race.name) for key, race in RACES.items()]
CLASS_CHOICES = [(key, cls.name) for key, cls in CLASSES.items()]


class Campaign(models.Model):
    """Partida individual. Pertenece a un usuario y es la unidad de aislamiento.

    `revision` se incrementa en cada resolución de turno confirmada; permite
    rechazar propuestas obsoletas (ver README, «Flujo de una acción»).
    """

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='campaigns',
    )
    title = models.CharField('título', max_length=80)
    scenario = models.CharField('escenario', max_length=50, default='villa_del_roble')
    revision = models.PositiveIntegerField(default=0)
    # Tiempo de juego transcurrido desde el inicio, en segundos (lo suma cada resultado del motor).
    elapsed_seconds = models.PositiveBigIntegerField('tiempo de juego (s)', default=0)
    # Dónde está el héroe. Vacío mientras el escenario no tenga lugares (world.Scenario).
    place = models.ForeignKey('world.Place', verbose_name='lugar', null=True, blank=True,
                              on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return self.title


class Hero(models.Model):
    """Héroe de una partida, según «Aventuras Épicas» (ver docs/reglas_aventuras_epicas.md).

    `race` y `hero_class` guardan la clave del catálogo del motor. Los PV pueden ser
    negativos (hasta −10, momento en que el héroe muere). Los atributos ya incluyen el
    modificador racial.
    """

    campaign = models.OneToOneField(Campaign, on_delete=models.CASCADE, related_name='hero')
    name = models.CharField('nombre', max_length=50)
    race = models.CharField('raza', max_length=20, choices=RACE_CHOICES)
    hero_class = models.CharField('clase', max_length=20, choices=CLASS_CHOICES)

    level = models.PositiveSmallIntegerField(
        'nivel', default=1, validators=[MinValueValidator(1), MaxValueValidator(AE_RULESET.max_level)],
    )
    xp = models.PositiveIntegerField('experiencia', default=0)

    hp = models.IntegerField('salud', default=16)
    max_hp = models.PositiveIntegerField('salud máxima', default=16)
    mp = models.PositiveIntegerField('maná', default=0)
    max_mp = models.PositiveIntegerField('maná máximo', default=0)

    strength = models.PositiveSmallIntegerField('fuerza', default=10)
    dexterity = models.PositiveSmallIntegerField('destreza', default=10)
    mind = models.PositiveSmallIntegerField('mente', default=10)

    # Lo que lleva puesto no se guarda aquí: lo dicen sus objetos del inventario (`loadout`).

    skills = models.JSONField('habilidades', default=dict, blank=True)  # clave -> nivel
    skill_points = models.PositiveSmallIntegerField('puntos de habilidad', default=0)
    money = models.PositiveIntegerField('dinero (mc)', default=0)  # en monedas de cobre (engine/economy.py)
    attribute_points = models.PositiveSmallIntegerField('puntos de atributo', default=0)
    # Iniciativa en el combate en curso; vacía fuera de combate (la gestiona el motor).
    initiative = models.SmallIntegerField('iniciativa', null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(hp__lte=F('max_hp')), name='hero_hp_lte_max_hp'),
            models.CheckConstraint(condition=Q(hp__gte=HERO_DIES_AT), name='hero_hp_gte_minus_10'),
            models.CheckConstraint(condition=Q(max_hp__gte=1), name='hero_max_hp_gte_1'),
            models.CheckConstraint(condition=Q(mp__lte=F('max_mp')), name='hero_mp_lte_max_mp'),
            models.CheckConstraint(condition=Q(level__gte=1), name='hero_level_gte_1'),
            models.CheckConstraint(condition=Q(level__lte=AE_RULESET.max_level), name='hero_level_lte_max'),
        ]

    def __str__(self):
        return self.name

    @property
    def attributes(self) -> Attributes:
        return Attributes(fue=self.strength, des=self.dexterity, men=self.mind)

    @property
    def is_spellcaster(self) -> bool:
        return CLASSES[self.hero_class].spellcasting is not None

    @property
    def is_down(self) -> bool:
        return self.hp <= 0

    @property
    def is_dead(self) -> bool:
        return self.hp <= HERO_DIES_AT

    @property
    def status(self) -> str:
        """Estado para la interfaz: 'dead', 'down' o 'ok'."""
        return 'dead' if self.is_dead else 'down' if self.is_down else 'ok'

    @property
    def xp_next(self) -> int:
        """PX necesarios para el siguiente nivel (los PX se reinician al subir)."""
        return xp_to_next_level(self.level)

    @cached_property
    def loadout(self) -> Loadout:
        """Lo que lleva puesto, según sus objetos del inventario: es la única fuente (E2).

        Para mostrarlo es tolerante: un objeto puesto que ya no se puede llevar (solo pasa si se
        tocan los datos sin el admin) no cuenta, y lo avisa el registro. El turno, en cambio, se
        rechaza (`HeroState` no lo admite).
        """
        worn = {}
        for row in self.items.select_related('item').filter(equipped=True) if self.pk else ():
            kind, base = row.item.kind, row.item.base
            if base in SLOT_TABLES.get(kind, ()) and kind not in worn:
                worn[kind] = base
            else:
                logger.error('Objeto puesto que no se puede llevar: %s en el héroe %s', row.item.slug, self.pk)
        try:
            return Loadout(**worn)
        except ValueError:  # p. ej. un arma a dos manos con escudo
            logger.error('Equipo imposible en el héroe %s: %s', self.pk, worn)
            return Loadout(armor=worn.get('armor'), weapon=worn.get('weapon'))

    def forget_loadout(self) -> None:
        """Olvida el equipo leído: hay que llamarlo tras cambiar su inventario."""
        self.__dict__.pop('loadout', None)

    def refresh_from_db(self, *args, **kwargs):
        self.forget_loadout()
        super().refresh_from_db(*args, **kwargs)

    @property
    def armor(self) -> str:
        """Clave del reglamento de la armadura puesta ('' = ninguna)."""
        return self.loadout.armor or ''

    @property
    def shield(self) -> str:
        return self.loadout.shield or ''

    @property
    def weapon(self) -> str:
        """'' = sin arma: se pelea con los puños."""
        return self.loadout.weapon or ''

    @property
    def armor_name(self) -> str:
        return ARMORS[self.armor].name if self.armor else ''

    @property
    def shield_name(self) -> str:
        return SHIELDS[self.shield].name if self.shield else ''

    @property
    def weapon_def(self):
        return self.loadout.weapon_def

    @property
    def combat(self):
        """CA, ataque y daño con el equipo actual. Los calcula el motor (M11)."""
        return combat_profile(self.hero_class, self.attributes, self.level, self.loadout)

    @property
    def armor_class(self) -> int:
        return self.combat.armor_class

    @property
    def attack(self):
        """Bono de ataque y daño del arma equipada."""
        return self.combat.attack

    def to_state(self, items=None) -> HeroState:
        """Estado para el motor. `items` permite pasar el inventario ya leído (y bloqueado). Lo que
        lleva puesto lo deduce el motor de esos objetos. ValueError si los datos no son válidos."""
        if items is None:
            items = self.items.select_related('item') if self.pk else ()
        return HeroState(
            name=self.name, class_key=self.hero_class, level=self.level, xp=self.xp,
            attrs=self.attributes, skills=dict(self.skills), hp=self.hp, max_hp=self.max_hp,
            mp=self.mp, max_mp=self.max_mp, initiative=self.initiative,
            money=self.money, items=tuple(i.to_carried() for i in items),
        )

    def to_combatant(self) -> Combatant:
        """El héroe como participante de combate (CA y ataque del motor)."""
        return self.to_state().combatant

    def clean(self):
        """En el admin: lo que el motor no aceptaría (PX que ya dan el nivel siguiente, maná por encima
        del máximo, habilidades negativas…) no se guarda, en vez de romper el siguiente turno (E3)."""
        super().clean()
        if self.hero_class not in CLASSES or self.max_hp is None or self.hp is None:
            return  # ya lo señalan los campos
        try:
            check_state(self.to_state())
        except (ValueError, TypeError) as error:
            raise ValidationError(f'El motor no admite este héroe: {error}') from None


class InventoryItem(models.Model):
    """Objeto que lleva el héroe, con sus unidades. `equipped`: una de ellas está puesta.

    Es la única fuente de lo que lleva puesto: el motor saca de aquí la armadura, el escudo y el
    arma (`Item.base`). Solo lo cambian las acciones del motor (equipar, quitar, comprar, vender).
    """

    hero = models.ForeignKey(Hero, on_delete=models.CASCADE, related_name='items')
    item = models.ForeignKey('world.Item', verbose_name='objeto', on_delete=models.PROTECT, related_name='+')
    quantity = models.PositiveSmallIntegerField('unidades', default=1)
    equipped = models.BooleanField('puesto', default=False)

    class Meta:
        verbose_name = 'objeto del inventario'
        verbose_name_plural = 'inventario'
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(fields=['hero', 'item'], name='inventory_unique_item'),
            models.CheckConstraint(condition=Q(quantity__gte=1), name='inventory_quantity_gte_1'),
        ]

    def __str__(self):
        return f'{self.item} ×{self.quantity}'

    def to_carried(self) -> Carried:
        return Carried(self.item.slug, self.item.spec, self.quantity, self.equipped)


class Purchase(models.Model):
    """Unidades que una partida ha comprado de un artículo: las existencias de cada tienda son
    las mismas para todas las partidas al empezar y cada una gasta las suyas."""

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='purchases')
    offer = models.ForeignKey('world.ShopItem', on_delete=models.CASCADE, related_name='+')
    quantity = models.PositiveIntegerField('unidades compradas', default=0)

    class Meta:
        verbose_name = 'compra'
        constraints = [models.UniqueConstraint(fields=['campaign', 'offer'], name='purchase_unique_offer')]

    def __str__(self):
        return f'{self.quantity} × {self.offer_id} ({self.campaign_id})'


class Foe(models.Model):
    """Enemigo presente en la partida. `ref` es el identificador visible (p. ej. «lobo_1»)."""

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='foes')
    ref = models.CharField(max_length=40)
    monster = models.CharField('monstruo', max_length=40)  # clave de engine.bestiary
    name = models.CharField('nombre', max_length=50)
    hp = models.IntegerField('salud')
    max_hp = models.PositiveIntegerField('salud máxima')
    armor_class = models.PositiveSmallIntegerField('clase de armadura')
    attack_bonus = models.SmallIntegerField('bono de ataque')
    damage = models.CharField('daño', max_length=20)  # notación de dados, p. ej. «1d6+1»
    xp_reward = models.PositiveSmallIntegerField('PX de recompensa', default=0)
    initiative_bonus = models.SmallIntegerField('bono de iniciativa', default=0)
    # Iniciativa en el combate en curso; vacía hasta que la tira (la gestiona el motor).
    initiative = models.SmallIntegerField('iniciativa', null=True, blank=True)
    active = models.BooleanField('activo', default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['campaign', 'ref'], name='foe_unique_ref_per_campaign'),
            models.CheckConstraint(condition=Q(hp__lte=F('max_hp')), name='foe_hp_lte_max_hp'),
        ]

    def __str__(self):
        return f'{self.name} ({self.ref})'

    def clean(self):
        """En el admin: un daño que no son dados («1d6+1») rompería el combate a mitad del turno (E3)."""
        super().clean()
        try:
            DiceSpec.parse(self.damage)
        except (ValueError, TypeError):
            raise ValidationError({'damage': 'Escríbelo en notación de dados, por ejemplo «1d6+1».'}) from None

    def to_state(self) -> FoeState:
        # Cuándo muere un monstruo lo decide el motor (FoeState.monster).
        return FoeState.monster(
            self.ref, name=self.name, hp=self.hp, max_hp=self.max_hp, armor_class=self.armor_class,
            attack_bonus=self.attack_bonus, damage=DiceSpec.parse(self.damage), xp_reward=self.xp_reward,
            initiative_bonus=self.initiative_bonus, initiative=self.initiative,
        )


def narration_lease() -> timedelta:
    """Tiempo que una narración en curso tiene reservado su turno. Pasado ese tiempo se da por
    abandonada (proceso caído) y otra petición puede volver a intentarla."""
    return timedelta(seconds=settings.OLLAMA_TIMEOUT + settings.OLLAMA_QUEUE_WAIT + 15)


class Turn(models.Model):
    """Una acción del jugador y su resolución.

    Ciclo: RECEIVED → (REJECTED | PENDING_NARRATION → COMPLETE). `(campaign, request_id)` es
    único: reenviar la misma petición no repite efectos. La narración va aparte del resultado:
    `narration_started_at` reserva el turno mientras se narra (nadie lo narra dos veces) y
    `narration_attempts` cuenta los intentos fallidos.
    """

    class Status(models.TextChoices):
        RECEIVED = 'received', 'Recibido'
        REJECTED = 'rejected', 'Rechazado'
        PENDING_NARRATION = 'pending_narration', 'Narración pendiente'
        COMPLETE = 'complete', 'Completo'

    class Source(models.TextChoices):
        TEXT = 'text', 'Texto del jugador'      # lo interpreta el Maestro de Juego
        ACTION = 'action', 'Botón de la partida'  # moverse, comerciar, equiparse: sin modelo

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='turns')
    request_id = models.UUIDField('identificador de petición')
    player_text = models.CharField('acción', max_length=500)
    source = models.CharField('origen', max_length=10, choices=Source.choices, default=Source.TEXT)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RECEIVED)
    revision_seen = models.PositiveIntegerField('revisión mostrada al jugador')
    revision_after = models.PositiveIntegerField('revisión resultante', null=True, blank=True)
    intent = models.JSONField('intención', null=True, blank=True)
    events = models.JSONField('eventos', default=list, blank=True)
    rejection_reason = models.CharField('motivo del rechazo', max_length=200, blank=True)
    narration = models.TextField('narración', blank=True)
    narration_started_at = models.DateTimeField('narración en curso desde', null=True, blank=True)
    narration_attempts = models.PositiveSmallIntegerField('intentos fallidos de narración', default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(fields=['campaign', 'request_id'], name='turn_unique_request_per_campaign'),
        ]
        indexes = [models.Index(fields=['created_at'], name='turn_created_at')]  # límite de acciones

    def __str__(self):
        return f'Turno {self.pk} de {self.campaign_id}'

    @property
    def narration_state(self) -> str:
        """Con la narración pendiente: 'running' (alguien la está pidiendo), 'queued' (aún no se
        ha intentado: la página la pide sola) o 'failed' (falló: se ofrece reintentar)."""
        if self.status != self.Status.PENDING_NARRATION:
            return ''
        if self.narration_started_at and self.narration_started_at > timezone.now() - narration_lease():
            return 'running'
        return 'failed' if self.narration_attempts else 'queued'


class ModelSlot(models.Model):
    """Plaza para una llamada al modelo. Hay `OLLAMA_MAX_CONCURRENT` y se reservan con una sola
    sentencia UPDATE, así que el tope vale entre procesos. Una plaza caducada (proceso caído)
    se puede volver a usar. `player` dice de quién es la llamada, para que nadie ocupe más de
    `OLLAMA_MAX_PER_PLAYER` a la vez (B7)."""

    holder = models.CharField('ocupada por', max_length=32, blank=True)
    until = models.DateTimeField('reservada hasta', null=True, blank=True)
    player = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name='jugador', null=True, blank=True,
                               on_delete=models.SET_NULL, related_name='+')

    class Meta:
        verbose_name = 'plaza de llamada al modelo'
        verbose_name_plural = 'plazas de llamada al modelo'

    def __str__(self):
        return f'Plaza {self.pk}'


class AIInvocation(models.Model):
    """Trazabilidad técnica de una llamada al modelo. Sin prompts ni secretos."""

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='ai_invocations')
    turn = models.ForeignKey(Turn, on_delete=models.CASCADE, null=True, blank=True,
                             related_name='ai_invocations')
    kind = models.CharField(max_length=20)  # 'interpret' | 'narrate'
    model = models.CharField(max_length=100)
    prompt_version = models.CharField(max_length=20)
    duration_ms = models.PositiveIntegerField()
    ok = models.BooleanField()
    error = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.kind} {self.model} ({"ok" if self.ok else "error"})'
