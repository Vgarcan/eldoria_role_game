"""Lugares: el árbol, la ficha con su zona en el mapa de fuera y sus caminos, y borrarlos."""
from django.contrib import messages
from django.db.models import ProtectedError, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from world.maps import map_view
from world.models import Place, Route

from ..access import can, taller_view
from ..forms import PlaceForm, RouteForm, RouteMinutesForm
from .common import as_saved, back_to_panel, posted, save_form, split_messages

ROUTES = 'caminos'  # el panel de caminos de la ficha (y sus avisos)


def place_tree() -> list[tuple[Place, int]]:
    """Todos los lugares, cada uno con su profundidad, en el orden del árbol."""
    places = list(Place.objects.select_related('map', 'image').order_by('order', 'name'))
    by_parent: dict[int | None, list[Place]] = {}
    for place in places:
        by_parent.setdefault(place.parent_id, []).append(place)
    tree, seen = [], set()

    def walk(parent_id, depth):
        for place in by_parent.get(parent_id, []):
            if place.pk not in seen:
                seen.add(place.pk)
                tree.append((place, depth))
                walk(place.pk, depth + 1)

    walk(None, 0)
    return tree


@taller_view('world.view_place')
def place_list(request):
    return render(request, 'taller/place_list.html', {'section': 'places', 'tree': place_tree()})


def zone_editor(form: PlaceForm, place: Place | None) -> dict | None:
    """Lo que necesita el editor de zonas: el mapa del lugar de fuera, las zonas de los demás
    lugares que hay en él y la de este, en píxeles del mapa."""
    owner = form.zone_owner()
    if owner is None or not owner.map.width:
        return None
    width, height = owner.map.width, owner.map.height
    others = []
    for child in owner.children.exclude(pk=getattr(place, 'pk', None)):
        if child.has_area:
            x, y, w, h = child.area_x * width, child.area_y * height, child.area_w * width, child.area_h * height
            # En la mitad derecha, el nombre va pegado al borde derecho de la zona, hacia dentro del mapa.
            right = child.area_x + child.area_w / 2 > 0.5
            others.append({'name': child.display_name, 'x': x, 'y': y, 'w': w, 'h': h, 'right': right,
                           'label_x': x + w if right else x})
    return {'owner': owner, 'url': owner.map.file.url, 'width': width, 'height': height, 'others': others,
            'label_size': max(width, height) / 45}


def route_minutes_form(route: Route, data=None) -> RouteMinutesForm:
    # Un formulario por camino en la misma página: cada uno con sus propios id.
    return RouteMinutesForm(data, instance=route, auto_id=f'id_camino_{route.pk}_%s', label_suffix='')


def _place_page(request, form: PlaceForm, place: Place | None, *, route_form: RouteForm | None = None,
                route_forms: dict[int, RouteMinutesForm] | None = None):
    """La ficha del lugar. Si un camino no se ha podido guardar, se vuelve a ella con su error."""
    links = []
    if place is not None and not place.is_container:
        route_forms = route_forms or {}
        links = [(link, link.route and (route_forms.get(link.route.pk) or route_minutes_form(link.route)))
                 for link in place.connections()]
        route_form = route_form or RouteForm(origin=place, label_suffix='')
    top_messages, panel_messages = split_messages(request, ROUTES)
    context = {
        'section': 'places', 'form': form, 'place': place, 'zone': zone_editor(form, place),
        'preview': map_view(place) if place else None,
        'children': list(place.children.order_by('order', 'name')) if place else [],
        'shops': list(place.shops.order_by('name')) if place else [],
        'links': links, 'route_form': route_form,
        'top_messages': top_messages, 'panel_messages': panel_messages,
    }
    if place is not None and can(request.user, 'world.delete_place'):
        context.update(delete_blockers=place.delete_blockers(), delete_stranded=place.stranded_by_delete(),
                       route_count=Route.objects.filter(Q(origin=place) | Q(destination=place)).count())
    return render(request, 'taller/place_form.html', context)


def _place_form(request, form: PlaceForm, place: Place | None):
    if request.method == 'POST' and form.is_valid():
        stranded = form.instance.left_without_exit()  # antes de guardar: se compara con lo guardado
        zones_elsewhere = form.zones_on_old_map()
        saved = save_form(form)
        if saved is not None:
            if form.zone_dropped:
                messages.warning(request, _('La zona de antes era del mapa de otro lugar y se ha quitado: '
                                            'márcala en el mapa nuevo.'))
            if zones_elsewhere:
                names = ', '.join(child.display_name for child in zones_elsewhere)
                messages.warning(request, (_('Las zonas de lo que hay dentro (%(places)s) se marcaron en el mapa '
                                             'anterior: revísalas en el nuevo.') if saved.map_id else
                                           _('Sin mapa propio, lo que hay dentro (%(places)s) ya no se ve en '
                                             'ningún mapa: dale otro o quítales la zona.')) % {'places': names})
            for end in stranded:
                messages.warning(request, _('%(place)s se ha quedado sin salida: quien juegue allí no podrá irse.')
                                 % {'place': end.display_name})
            messages.success(request, _('Guardado: %(place)s.') % {'place': saved.display_name})
            return redirect('taller:place_edit', slug=saved.slug)
    return _place_page(request, form, as_saved(place))


@taller_view('world.add_place')
def place_create(request):
    initial = {}
    if inside := Place.objects.filter(slug=request.GET.get('dentro', '')).first():
        initial['parent'] = inside
    form = PlaceForm(posted(request), initial=initial, label_suffix='')
    return _place_form(request, form, None)


@taller_view('world.change_place')
def place_edit(request, slug):
    place = get_object_or_404(Place.objects.select_related('parent__map', 'map', 'image'), slug=slug)
    form = PlaceForm(posted(request), instance=place, label_suffix='')
    return _place_form(request, form, place)


@taller_view('world.delete_place')
@require_POST
def place_delete(request, slug):
    """Borrar un lugar. Se van con él sus caminos; lo que lo impide (lugares dentro, partidas,
    tiendas, un escenario que empieza en él…) se quita antes, para no perder nada sin querer."""
    place = get_object_or_404(Place.objects.select_related('parent'), slug=slug)
    if blockers := place.delete_blockers():
        messages.error(request, ' '.join(blockers))
        return redirect('taller:place_edit', slug=place.slug)
    stranded, parent, name = place.stranded_by_delete(), place.parent, place.display_name
    try:
        place.delete()
    except ProtectedError:  # alguien ha empezado una partida o ha puesto algo dentro justo ahora
        messages.error(request, _('Ahora mismo se usa: no se ha borrado.'))
        return redirect('taller:place_edit', slug=place.slug)
    messages.success(request, _('Lugar borrado: %(place)s.') % {'place': name})
    for end in stranded:
        messages.warning(request, _('%(place)s se ha quedado sin salida: quien juegue allí no podrá irse.')
                         % {'place': end.display_name})
    if parent is not None and can(request.user, 'world.change_place'):
        return redirect('taller:place_edit', slug=parent.slug)
    return redirect('taller:place_list')


# ------------------------------------------------------------------------------- Caminos
def _route_name(route: Route) -> str:
    return f'{route.origin.display_name} ↔ {route.destination.display_name}'


def _route_side(request, route: Route) -> Place:
    """El lugar desde cuya ficha se ha tocado el camino (uno de sus dos extremos), para volver a ella."""
    return route.destination if request.POST.get('desde') == route.destination.slug else route.origin


def _back_to_routes(place: Place):
    return back_to_panel('taller:place_edit', ROUTES, slug=place.slug)


def _place_page_for_route(request, place: Place, **forms):
    return _place_page(request, PlaceForm(instance=place, label_suffix=''), place, **forms)


@taller_view('world.add_route', 'world.change_place')  # su error se ve en la ficha del lugar
@require_POST
def route_create(request, slug):
    place = get_object_or_404(Place.objects.select_related('parent__map', 'map', 'image'), slug=slug)
    if place.is_container:
        raise Http404
    form = RouteForm(request.POST, origin=place, label_suffix='')
    if form.is_valid() and (route := save_form(form)):
        messages.success(request, _('Camino añadido: %(route)s.') % {'route': _route_name(route)}, extra_tags=ROUTES)
        return _back_to_routes(place)
    return _place_page_for_route(request, place, route_form=form)


@taller_view('world.change_route', 'world.change_place')
@require_POST
def route_edit(request, pk):
    route = get_object_or_404(Route.objects.select_related('origin', 'destination'), pk=pk)
    place = _route_side(request, route)
    form = route_minutes_form(route, request.POST)
    if form.is_valid() and save_form(form):
        messages.success(request, _('Guardado: %(route)s.') % {'route': _route_name(route)}, extra_tags=ROUTES)
        return _back_to_routes(place)
    return _place_page_for_route(request, place, route_forms={route.pk: form})


@taller_view('world.delete_route', 'world.change_place')
@require_POST
def route_delete(request, pk):
    """Quitar un camino. Si un extremo se queda sin salida, se avisa: quien juegue allí no podrá
    irse hasta que tenga otra."""
    route = get_object_or_404(Route.objects.select_related('origin', 'destination'), pk=pk)
    place, name = _route_side(request, route), _route_name(route)
    route.delete()
    messages.success(request, _('Camino quitado: %(route)s.') % {'route': name}, extra_tags=ROUTES)
    for end in (route.origin, route.destination):
        if not end.exits():
            messages.warning(request, _('%(place)s se ha quedado sin salida: quien juegue allí no podrá irse.')
                             % {'place': end.display_name}, extra_tags=ROUTES)
    return _back_to_routes(place)
