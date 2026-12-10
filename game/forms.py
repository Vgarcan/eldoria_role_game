import re

from django import forms
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from engine.actions import MAX_ID_LEN, MAX_QUANTITY, WORLD_ACTIONS, Intent, IntentError
from engine.catalog import ATTRIBUTE_KEYS, SKILLS
from engine.character import (
    Attributes,
    apply_race,
    assign_attributes,
    hero_max_mana,
    initial_hp,
    recalculated_mana,
    roll_attribute_set,
    spend_attribute_points,
    spend_skill_points,
)
from engine.dice import RandomDice
from engine.economy import starting_money
from engine.rules import AE_RULESET

from .limits import campaign_limit_reason
from .models import Campaign, Hero
from .world_state import give_starting_pack, start_place

MAX_REVISION = 2**31 - 1  # rango de PositiveIntegerField en todas las bases de datos

ATTRIBUTE_NAMES = {'fue': _('Fuerza'), 'des': _('Destreza'), 'men': _('Mente')}
ATTRIBUTE_CHOICES = [('', _('Elige un atributo')), *ATTRIBUTE_NAMES.items()]

# Nombre del héroe: palabras de letras separadas por un espacio, un guion o un apóstrofo.
HERO_NAME = re.compile(r"[^\W\d_]+(?:[ '’-][^\W\d_]+)*")
HERO_NAME_MAX = 40

# Error claro por raza (el motor da un mensaje técnico, pensado para desarrolladores).
RACE_CHOICE_ERRORS = {
    'humano': _('El humano elige dos atributos distintos.'),
    'elfo': _('El elfo elige Mente o Destreza.'),
    'semielfo': _('El semielfo elige un atributo distinto de Destreza.'),
}
NO_RACE_CHOICE = _('Esta raza no elige atributos: deja los campos en blanco.')


class NewCampaignForm(forms.ModelForm):
    """Crea una partida y su héroe a la vez.

    Las tiradas de atributos y de PV las hace el servidor (nunca el cliente) con la fuente
    de dados inyectable `dice`.
    """

    title = forms.CharField(label=_('Nombre de la aventura'), max_length=80)
    race_choice_1 = forms.ChoiceField(
        label=_('Atributo racial'), choices=ATTRIBUTE_CHOICES, required=False,
        help_text=_('Humano: dos atributos distintos (+1 a cada uno). Elfo: Mente o Destreza (+2). '
                    'Semielfo: un atributo distinto de Destreza (+1; además +1 a Destreza). '
                    'Enano, mediano y gnomo: déjalo en blanco.'),
    )
    race_choice_2 = forms.ChoiceField(
        label=_('Segundo atributo racial (solo humano)'), choices=ATTRIBUTE_CHOICES, required=False,
    )

    field_order = ['title', 'name', 'race', 'hero_class', 'race_choice_1', 'race_choice_2']

    class Meta:
        model = Hero
        fields = ['name', 'race', 'hero_class']
        labels = {'name': _('Nombre del héroe'), 'race': _('Raza'), 'hero_class': _('Clase')}
        # Se pintan como tarjetas elegibles en la plantilla (game/partials/_choice_cards.html).
        widgets = {'race': forms.RadioSelect, 'hero_class': forms.RadioSelect}

    def __init__(self, *args, owner, dice=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner
        self.dice = dice or RandomDice()
        # Idioma de la historia (el del navegador al crearla).

    def _race_choices(self):
        data = self.cleaned_data
        return tuple(c for c in (data.get('race_choice_1'), data.get('race_choice_2')) if c)

    def clean_name(self):
        """Solo letras y separadores (S7): el nombre llega al Maestro de Juego y no debe poder
        colar comillas, saltos de línea ni cifras en los hechos que se le dan."""
        name = ' '.join(self.cleaned_data['name'].split())
        if len(name) > HERO_NAME_MAX or not HERO_NAME.fullmatch(name):
            raise forms.ValidationError(
                _('Usa solo letras, espacios, guiones y apóstrofos (hasta %(max)d caracteres).'),
                params={'max': HERO_NAME_MAX},
            )
        return name

    def clean(self):
        data = super().clean()
        if reason := campaign_limit_reason(self.owner.pk):  # B7
            raise forms.ValidationError(reason)
        race, hero_class = data.get('race'), data.get('hero_class')
        if race and hero_class:
            try:  # valida las elecciones raciales con las reglas del motor
                apply_race(Attributes(10, 10, 10), race, self._race_choices())
            except ValueError:
                self.add_error('race_choice_1', RACE_CHOICE_ERRORS.get(race, NO_RACE_CHOICE))
        return data

    @transaction.atomic
    def save(self, commit=True):
        data = self.cleaned_data
        rolls = roll_attribute_set(self.dice)
        base = assign_attributes(tuple(r.value for r in rolls), data['hero_class'])
        attrs = apply_race(base, data['race'], self._race_choices())
        hp = initial_hp(self.dice, attrs.fue)
        mana = hero_max_mana(data['hero_class'], attrs, 1)  # el motor decide quién tiene maná

        money, _roll = starting_money(self.dice)  # las 2d10 mo del pack de inicio

        campaign = Campaign.objects.create(owner=self.owner, title=data['title'])
        campaign.place = start_place(campaign.scenario)  # vacío si el escenario aún no tiene lugares
        if campaign.place is not None:
            campaign.save(update_fields=['place'])
        hero = super().save(commit=False)
        hero.campaign = campaign
        hero.strength, hero.dexterity, hero.mind = attrs.fue, attrs.des, attrs.men
        hero.hp = hero.max_hp = hp.total
        hero.mp = hero.max_mp = mana
        # AMBIGUO: se conceden 4 puntos de habilidad en el nivel 1 (el manual solo dice +4 por nivel).
        hero.skill_points = AE_RULESET.skill_points_per_level
        hero.money = money
        hero.save()
        give_starting_pack(hero)  # con lo de STARTER_KITS puesto: es lo que lleva
        return campaign


class SkillPointsForm(forms.Form):
    """Reparte los puntos de habilidad disponibles del héroe."""

    def __init__(self, *args, hero, **kwargs):
        super().__init__(*args, **kwargs)
        self.hero = hero
        for key, skill in SKILLS.items():
            self.fields[key] = forms.IntegerField(
                label=_(skill.name), min_value=0, max_value=hero.skill_points, required=False, initial=0,
            )

    def clean(self):
        data = super().clean()
        increases = {key: data.get(key) or 0 for key in SKILLS}
        try:
            self.new_levels, self.spent = spend_skill_points(
                self.hero.skills, increases, self.hero.skill_points,
            )
        except ValueError as error:
            raise forms.ValidationError(
                _('Has repartido más puntos de los que tienes (%(available)d).'),
                params={'available': self.hero.skill_points},
            ) from error
        if not self.spent:
            raise forms.ValidationError(_('Reparte al menos un punto.'))
        return data

    @transaction.atomic
    def save(self):
        """Reparte los puntos. Devuelve None si ya no quedan (doble envío del formulario)."""
        # Se relee con bloqueo para que dos envíos simultáneos no gasten los mismos puntos.
        hero = Hero.objects.select_for_update().get(pk=self.hero.pk)
        try:
            new_levels, spent = spend_skill_points(
                hero.skills, {key: self.cleaned_data.get(key) or 0 for key in SKILLS}, hero.skill_points,
            )
        except ValueError:
            return None
        hero.skills = new_levels
        hero.skill_points -= spent
        hero.save(update_fields=['skills', 'skill_points'])
        return hero

class AttributePointsForm(forms.Form):
    """Reparte los puntos de atributo: +1 a Fuerza, Destreza o Mente por punto."""

    def __init__(self, *args, hero, **kwargs):
        super().__init__(*args, **kwargs)
        self.hero = hero
        for key in ATTRIBUTE_KEYS:
            self.fields[key] = forms.IntegerField(
                label=ATTRIBUTE_NAMES[key], min_value=0, max_value=hero.attribute_points, required=False, initial=0,
            )

    def increases(self):
        return {key: self.cleaned_data.get(key) or 0 for key in ATTRIBUTE_KEYS}

    def clean(self):
        data = super().clean()
        try:
            _attrs, spent = spend_attribute_points(self.hero.attributes, self.increases(), self.hero.attribute_points)
        except ValueError as error:
            raise forms.ValidationError(
                _('Has repartido más puntos de los que tienes (%(available)d).'),
                params={'available': self.hero.attribute_points},
            ) from error
        if not spent:
            raise forms.ValidationError(_('Reparte al menos un punto.'))
        return data

    @transaction.atomic
    def save(self):
        """Sube los atributos. Devuelve None si ya no quedan puntos (doble envío del formulario).

        Lo que depende de los atributos (ataque, CA, habilidades) lo recalcula el motor al
        leerlos; solo el maná se guarda, así que se recalcula aquí con la regla del motor.
        """
        hero = Hero.objects.select_for_update().get(pk=self.hero.pk)
        try:
            attrs, spent = spend_attribute_points(hero.attributes, self.increases(), hero.attribute_points)
        except ValueError:
            return None
        hero.strength, hero.dexterity, hero.mind = attrs.fue, attrs.des, attrs.men
        hero.attribute_points -= spent
        hero.mp, hero.max_mp = recalculated_mana(hero.hero_class, attrs, hero.level, hero.mp, hero.max_mp)
        hero.save(update_fields=['strength', 'dexterity', 'mind', 'attribute_points', 'mp', 'max_mp'])
        return hero


class WorldActionForm(forms.Form):
    """Botón de la partida: moverse, comprar, vender, equiparse o quitarse algo.

    Solo comprueba la forma; si la acción se puede hacer (hay camino, llega el dinero…) lo decide
    el motor con el estado de la partida.
    """

    action = forms.ChoiceField(choices=[(a, a) for a in WORLD_ACTIONS])
    place = forms.SlugField(max_length=MAX_ID_LEN, required=False)
    item = forms.SlugField(max_length=MAX_ID_LEN, required=False)
    shop = forms.SlugField(max_length=MAX_ID_LEN, required=False)
    quantity = forms.IntegerField(min_value=1, max_value=MAX_QUANTITY, required=False)
    revision = forms.IntegerField(min_value=0, max_value=MAX_REVISION)
    request_id = forms.UUIDField()

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        fields = {'place_id': data.get('place') or None, 'item_id': data.get('item') or None,
                  'shop_id': data.get('shop') or None, 'quantity': data.get('quantity')}
        try:  # el esquema de cada acción es el del motor: aquí no se repite
            self.intent = Intent(data['action'], **{k: v for k, v in fields.items() if v is not None})
        except IntentError as error:
            raise forms.ValidationError(_('Petición no válida. Recarga la página e inténtalo de nuevo.')) from error
        return data
