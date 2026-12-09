from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q

from engine.catalog import ARMORS, CLASSES, RACES, SHIELDS, WEAPONS
from engine.character import Attributes, attack_profile, equipped_armor_class
from engine.rules import AE_RULESET, xp_to_next_level
from engine.dice import DiceSpec
from engine.state import Combatant, FoeState, HeroState

RACE_CHOICES = [(key, race.name) for key, race in RACES.items()]
CLASS_CHOICES = [(key, cls.name) for key, cls in CLASSES.items()]
ARMOR_CHOICES = [(key, a.name) for key, a in ARMORS.items()]
SHIELD_CHOICES = [(key, sh.name) for key, sh in SHIELDS.items()]
WEAPON_CHOICES = [(key, w.name) for key, w in WEAPONS.items()]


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
    # Idioma de la historia, fijado al crearla según el navegador. La narración, las
    # aclaraciones y los motivos de rechazo se guardan en él (la interfaz sigue al navegador).
    language = models.CharField('idioma', max_length=5, choices=settings.LANGUAGES, default='es')
    revision = models.PositiveIntegerField(default=0)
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

    # Equipo: clave del catálogo; vacío = nada (sin arma se pelea con los puños).
    armor = models.CharField('armadura', max_length=20, choices=ARMOR_CHOICES, blank=True)
    shield = models.CharField('escudo', max_length=20, choices=SHIELD_CHOICES, blank=True)
    weapon = models.CharField('arma', max_length=20, choices=WEAPON_CHOICES, blank=True)

    skills = models.JSONField('habilidades', default=dict, blank=True)  # clave -> nivel
    skill_points = models.PositiveSmallIntegerField('puntos de habilidad', default=0)
    attribute_points = models.PositiveSmallIntegerField('puntos de atributo', default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(hp__lte=F('max_hp')), name='hero_hp_lte_max_hp'),
            models.CheckConstraint(condition=Q(hp__gte=-10), name='hero_hp_gte_minus_10'),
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
        return self.hp <= -10

    @property
    def status(self) -> str:
        """Estado para la interfaz: 'dead', 'down' o 'ok'."""
        return 'dead' if self.is_dead else 'down' if self.is_down else 'ok'

    @property
    def xp_next(self) -> int:
        """PX necesarios para el siguiente nivel (los PX se reinician al subir)."""
        return xp_to_next_level(self.level)

    @property
    def armor_class(self) -> int:
        return equipped_armor_class(self.attributes, self.armor or None, self.shield or None)

    @property
    def weapon_def(self):
        return WEAPONS[self.weapon or 'pelea']

    @property
    def attack(self):
        """Bono de ataque y daño del arma equipada (motor)."""
        return attack_profile(self.attributes, self.level, self.hero_class, self.weapon_def)

    def to_state(self) -> HeroState:
        return HeroState(
            name=self.name, class_key=self.hero_class, level=self.level, xp=self.xp,
            attrs=self.attributes, skills=dict(self.skills), combatant=self.to_combatant(),
            mp=self.mp, max_mp=self.max_mp,
        )

    def to_combatant(self) -> Combatant:
        """Estado de combate que consume el motor."""
        profile = self.attack
        return Combatant(
            name=self.name, hp=self.hp, max_hp=self.max_hp, armor_class=self.armor_class,
            attack_bonus=profile.attack_bonus, damage=profile.damage, dies_at=-10,
        )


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
    active = models.BooleanField('activo', default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['campaign', 'ref'], name='foe_unique_ref_per_campaign'),
            models.CheckConstraint(condition=Q(hp__lte=F('max_hp')), name='foe_hp_lte_max_hp'),
        ]

    def __str__(self):
        return f'{self.name} ({self.ref})'

    def to_state(self) -> FoeState:
        # Los monstruos mueren a 0 PV (el manual solo define la muerte de personajes).
        combatant = Combatant(
            name=self.name, hp=self.hp, max_hp=self.max_hp, armor_class=self.armor_class,
            attack_bonus=self.attack_bonus, damage=DiceSpec.parse(self.damage), dies_at=0,
        )
        return FoeState(ref=self.ref, combatant=combatant, xp_reward=self.xp_reward)


class Turn(models.Model):
    """Una acción del jugador y su resolución.

    Ciclo: RECEIVED → (REJECTED | PENDING_NARRATION → COMPLETE). `(campaign, request_id)` es
    único: reenviar la misma petición no repite efectos.
    """

    class Status(models.TextChoices):
        RECEIVED = 'received', 'Recibido'
        REJECTED = 'rejected', 'Rechazado'
        PENDING_NARRATION = 'pending_narration', 'Narración pendiente'
        COMPLETE = 'complete', 'Completo'

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name='turns')
    request_id = models.UUIDField('identificador de petición')
    player_text = models.CharField('acción', max_length=500)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RECEIVED)
    revision_seen = models.PositiveIntegerField('revisión mostrada al jugador')
    revision_after = models.PositiveIntegerField('revisión resultante', null=True, blank=True)
    intent = models.JSONField('intención', null=True, blank=True)
    events = models.JSONField('eventos', default=list, blank=True)
    rejection_reason = models.CharField('motivo del rechazo', max_length=200, blank=True)
    narration = models.TextField('narración', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(fields=['campaign', 'request_id'], name='turn_unique_request_per_campaign'),
        ]

    def __str__(self):
        return f'Turno {self.pk} de {self.campaign_id}'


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
