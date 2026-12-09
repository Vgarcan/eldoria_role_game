from django import forms
from django.conf import settings
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from engine.catalog import CLASSES, SKILLS, STARTER_KITS
from engine.character import (
    Attributes, apply_race, assign_attributes, initial_hp, max_mana, roll_attribute_set,
    spend_skill_points,
)
from engine.dice import RandomDice
from engine.rules import AE_RULESET

from .models import Campaign, Hero

ATTRIBUTE_CHOICES = [('', _('Elige un atributo')), ('fue', _('Fuerza')), ('des', _('Destreza')), ('men', _('Mente'))]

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

    def __init__(self, *args, owner, dice=None, language=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner
        self.dice = dice or RandomDice()
        # Idioma de la historia (el del navegador al crearla).
        self.language = language if language in dict(settings.LANGUAGES) else settings.LANGUAGE_CODE

    def _race_choices(self):
        data = self.cleaned_data
        return tuple(c for c in (data.get('race_choice_1'), data.get('race_choice_2')) if c)

    def clean(self):
        data = super().clean()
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
        mana = max_mana(attrs, 1) if CLASSES[data['hero_class']].spellcasting else 0

        campaign = Campaign.objects.create(owner=self.owner, title=data['title'], language=self.language)
        hero = super().save(commit=False)
        hero.campaign = campaign
        hero.strength, hero.dexterity, hero.mind = attrs.fue, attrs.des, attrs.men
        kit = STARTER_KITS[data['hero_class']]
        hero.armor, hero.shield, hero.weapon = kit.armor or '', kit.shield or '', kit.weapon
        hero.hp = hero.max_hp = hp.total
        hero.mp = hero.max_mp = max(0, mana)
        # AMBIGUO: se conceden 4 puntos de habilidad en el nivel 1 (el manual solo dice +4 por nivel).
        hero.skill_points = AE_RULESET.skill_points_per_level
        hero.save()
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
        # Se relee con bloqueo para que dos envíos simultáneos no gasten los mismos puntos.
        hero = Hero.objects.select_for_update().get(pk=self.hero.pk)
        new_levels, spent = spend_skill_points(
            hero.skills, {key: self.cleaned_data.get(key) or 0 for key in SKILLS}, hero.skill_points,
        )
        hero.skills = new_levels
        hero.skill_points -= spent
        hero.save(update_fields=['skills', 'skill_points'])
        return hero
