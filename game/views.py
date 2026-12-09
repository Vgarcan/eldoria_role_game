"""Vistas de partidas. Toda consulta se limita al usuario propietario."""
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST

from engine.catalog import SKILLS
from engine.character import skill_bonus

from .forms import ATTRIBUTE_NAMES, AttributePointsForm, NewCampaignForm, SkillPointsForm
from .models import Campaign, Turn
from .scenes import scene_for
from .services import TurnConflict, TurnError, expire_stuck_turns, retry_narration, submit_turn

MAX_REVISION = 2**31 - 1  # rango de PositiveIntegerField en todas las bases de datos

# Abreviatura del atributo de cada habilidad.
ATTRIBUTE_ABBR = {'fue': gettext_lazy('FUE'), 'des': gettext_lazy('DES'), 'men': gettext_lazy('MEN')}

# Eventos que pasan a la crónica del diario (el resto solo se ve en el chat).
CHRONICLE_EVENTS = ('foe_defeated', 'level_up', 'hero_down', 'hero_dead', 'stabilized')


def _own_campaigns(user):
    return Campaign.objects.filter(owner=user).select_related('hero')


@login_required
def campaign_list(request):
    return render(request, 'game/campaign_list.html', {'campaigns': _own_campaigns(request.user)})


@login_required
def campaign_create(request):
    form = NewCampaignForm(request.POST or None, owner=request.user)
    if request.method == 'POST' and form.is_valid():
        campaign = form.save()
        return redirect('game:campaign_detail', pk=campaign.pk)
    return render(request, 'game/campaign_form.html', {'form': form})


@login_required
def campaign_detail(request, pk):
    # 404 (no 403) si la partida es de otro usuario: no revela que existe.
    campaign = get_object_or_404(_own_campaigns(request.user), pk=pk)
    expire_stuck_turns(campaign)  # ningún turno se queda «pensando» para siempre
    hero = campaign.hero
    chronicle, defeated = _chronicle(campaign)
    return render(request, 'game/campaign_detail.html', {
        'campaign': campaign, 'hero': hero, 'skill_rows': _skill_rows(hero, only_trained=True),
        'foes': campaign.foes.filter(active=True).order_by('id'),
        'turns': list(campaign.turns.order_by('-id')[:20])[::-1],
        'turn_count': campaign.turns.exclude(status=Turn.Status.REJECTED).count(),
        'chronicle': chronicle, 'foes_defeated': defeated,
        'scene': scene_for(campaign.scenario),
        # Texto del último envío fallido, para no perder lo escrito.
        'draft': request.session.pop('turn_draft', ''),
        'request_id': uuid.uuid4(),
    })


def _chronicle(campaign, limit=200):
    """Hechos notables de los últimos `limit` turnos (más recientes primero)."""
    entries, defeated = [], 0
    for turn in campaign.turns.only('id', 'events', 'created_at').order_by('-id')[:limit]:
        for event in turn.events:
            if event.get('type') in CHRONICLE_EVENTS:
                entries.append({'turn': turn, 'event': event})
                defeated += event['type'] == 'foe_defeated'
    return entries, defeated


@login_required
@require_POST
def turn_submit(request, pk):
    campaign = get_object_or_404(_own_campaigns(request.user), pk=pk)
    try:
        request_id = uuid.UUID(request.POST.get('request_id', ''))
        revision = int(request.POST.get('revision', ''))
        if not 0 <= revision <= MAX_REVISION:
            raise ValueError(revision)
    except ValueError:
        messages.error(request, _('Petición no válida. Recarga la página e inténtalo de nuevo.'))
        return redirect('game:campaign_detail', pk=campaign.pk)
    text = request.POST.get('text', '')
    # Desde la página (fetch) la narración se pide aparte; sin JS se narra en este mismo envío.
    from_page = request.headers.get('X-Requested-With') == 'fetch'
    try:
        turn = submit_turn(campaign, request_id=request_id, text=text, expected_revision=revision,
                           narrate=not from_page)
    except (TurnError, TurnConflict) as error:
        messages.error(request, str(error))
        request.session['turn_draft'] = text[:500]
    else:
        # Un rechazo ya se ve en el chat (no se repite como aviso); se devuelve el texto
        # al cuadro de acción para que el jugador pueda corregirlo y reintentar.
        if turn.status == Turn.Status.REJECTED:
            request.session['turn_draft'] = text[:500]
    return redirect('game:campaign_detail', pk=campaign.pk)


@login_required
@require_POST
def turn_narrate(request, pk, turn_pk):
    """Narra un turno ya resuelto: la primera vez la pide la página sola; después, el botón
    «Reintentar narración». El resultado no cambia."""
    campaign = get_object_or_404(_own_campaigns(request.user), pk=pk)
    turn = get_object_or_404(campaign.turns, pk=turn_pk)
    if turn.status == Turn.Status.PENDING_NARRATION:
        failed_before = turn.narration_attempts
        turn = retry_narration(turn)
        # Solo se avisa si falla un reintento: el primer fallo ya lo explica el propio turno.
        if turn.status == Turn.Status.PENDING_NARRATION and failed_before and turn.narration_attempts > failed_before:
            messages.error(request, _('El Maestro de Juego sigue sin poder narrar. Inténtalo de nuevo en un momento.'))
    return redirect('game:campaign_detail', pk=campaign.pk)


def _skill_rows(hero, *, only_trained=False):
    rows = [
        {
            'key': key, 'name': _(skill.name), 'attribute': ATTRIBUTE_ABBR[skill.attribute],
            'level': hero.skills.get(key, 0),
            'bonus': skill_bonus(hero.attributes, hero.hero_class, key, hero.skills),
        }
        for key, skill in SKILLS.items()
    ]
    return [r for r in rows if r['level']] if only_trained else rows


@login_required
def hero_skills(request, pk):
    campaign = get_object_or_404(_own_campaigns(request.user), pk=pk)
    hero = campaign.hero
    form = SkillPointsForm(request.POST or None, hero=hero)
    if request.method == 'POST' and form.is_valid():
        if form.save() is None:  # doble envío: el primero ya gastó los puntos
            messages.info(request, _('Esos puntos ya estaban repartidos.'))
        else:
            messages.success(request, _('Puntos de habilidad repartidos.'))
        return redirect('game:campaign_detail', pk=campaign.pk)
    rows = _skill_rows(hero)
    for row in rows:
        row['field'] = form[row['key']]
    return render(request, 'game/hero_skills.html', {
        'campaign': campaign, 'hero': hero, 'form': form, 'rows': rows,
    })


@login_required
def hero_attributes(request, pk):
    """Reparte los puntos de atributo que da subir de nivel (niveles múltiplos de 3)."""
    campaign = get_object_or_404(_own_campaigns(request.user), pk=pk)
    hero = campaign.hero
    form = AttributePointsForm(request.POST or None, hero=hero)
    if request.method == 'POST' and form.is_valid():
        if form.save() is None:  # doble envío: el primero ya gastó los puntos
            messages.info(request, _('Esos puntos ya estaban repartidos.'))
        else:
            messages.success(request, _('Puntos de atributo repartidos.'))
        return redirect('game:campaign_detail', pk=campaign.pk)
    rows = [
        {'key': key, 'name': ATTRIBUTE_NAMES[key], 'attribute': ATTRIBUTE_ABBR[key],
         'level': hero.attributes.value(key), 'bonus': hero.attributes.bonus(key), 'field': form[key]}
        for key in ('fue', 'des', 'men')
    ]
    return render(request, 'game/hero_attributes.html', {
        'campaign': campaign, 'hero': hero, 'form': form, 'rows': rows,
    })
