"""Escenarios: dónde empieza cada aventura. Las partidas guardan la clave de su escenario y, mientras
no tienen lugar, la usan para encontrar dónde empezar (game/world_state.py)."""
from django.apps import apps
from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from world.maps import map_view
from world.models import Scenario, new_campaign_scenario

from ..access import taller_view
from ..forms import ScenarioForm
from .common import as_saved, posted, save_form


def _campaigns_per_scenario() -> dict[str, int]:
    campaigns = apps.get_model('game', 'Campaign').objects
    return dict(campaigns.values('scenario').annotate(n=Count('pk')).values_list('scenario', 'n'))


@taller_view('world.view_scenario')
def scenario_list(request):
    scenarios = list(Scenario.objects.select_related('start').order_by('name'))
    playing = _campaigns_per_scenario()
    default = new_campaign_scenario()
    return render(request, 'taller/scenario_list.html', {
        'section': 'scenarios', 'rows': [(scenario, playing.get(scenario.slug, 0)) for scenario in scenarios],
        'default': default, 'default_missing': all(scenario.slug != default for scenario in scenarios),
    })


def _scenario_page(request, form: ScenarioForm, scenario: Scenario | None):
    context = {'section': 'scenarios', 'form': form, 'scenario': scenario}
    if scenario is not None:
        start = scenario.start
        context.update(start=start, preview=map_view(start), exits=start.exits(),
                       playing=scenario.campaigns().count(), blockers=scenario.delete_blockers())
    return render(request, 'taller/scenario_form.html', context)


def _scenario_form(request, form: ScenarioForm, scenario: Scenario | None):
    if request.method == 'POST' and form.is_valid() and (saved := save_form(form)):
        messages.success(request, _('Guardado: %(scenario)s.') % {'scenario': saved.display_name})
        return redirect('taller:scenario_edit', slug=saved.slug)
    return _scenario_page(request, form, as_saved(scenario))


@taller_view('world.add_scenario')
def scenario_create(request):
    # Desde el aviso «las partidas nuevas no tienen dónde empezar»: con la clave que buscan.
    default = new_campaign_scenario()
    initial = {'slug': default} if request.GET.get('clave') == default else {}
    return _scenario_form(request, ScenarioForm(posted(request), initial=initial, label_suffix=''), None)


@taller_view('world.change_scenario')
def scenario_edit(request, slug):
    scenario = get_object_or_404(Scenario.objects.select_related('start__parent__map', 'start__map'), slug=slug)
    return _scenario_form(request, ScenarioForm(posted(request), instance=scenario, label_suffix=''), scenario)


@taller_view('world.delete_scenario')
@require_POST
def scenario_delete(request, slug):
    scenario = get_object_or_404(Scenario, slug=slug)
    if blockers := scenario.delete_blockers():
        messages.error(request, ' '.join(blockers))
        return redirect('taller:scenario_edit', slug=scenario.slug)
    name = scenario.display_name
    scenario.delete()
    messages.success(request, _('Escenario borrado: %(scenario)s.') % {'scenario': name})
    return redirect('taller:scenario_list')
