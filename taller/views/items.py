"""Catálogo de objetos: lo que se lleva, se compra y se vende en cualquier partida."""
from django.apps import apps
from django.contrib import messages
from django.db.models import Count, ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from game.templatetags.game_ui import ITEM_KINDS
from world.models import Item, ShopItem

from ..access import taller_view
from ..forms import ItemForm
from .common import as_saved, posted, save_form


def _inventory():
    return apps.get_model('game', 'InventoryItem').objects


def delete_blockers(item: Item, offers: list, carried: int) -> list[str]:
    """Por qué no se puede borrar un objeto (vacío: se puede). Borrarlo dejaría sin él a quien lo
    lleva, a las tiendas que lo venden o a los héroes nuevos."""
    reasons = []
    if item.in_starter_pack:
        reasons.append(_('Está en los packs de inicio del manual: los héroes nuevos lo reciben.'))
    if carried:
        reasons.append(ngettext('Lo lleva %(n)s héroe.', 'Lo llevan %(n)s héroes.', carried) % {'n': carried})
    if offers:
        reasons.append(_('Se vende en alguna tienda: quítalo antes de ella.'))
    return reasons


@taller_view('world.view_item')
def item_list(request):
    kind = request.GET.get('tipo', '')
    items = Item.objects.select_related('image').order_by('kind', 'name')
    if kind in ITEM_KINDS:
        items = items.filter(kind=kind)
    selling = dict(ShopItem.objects.values('item').annotate(n=Count('shop')).values_list('item', 'n'))
    rows = [(item, selling.get(item.pk, 0)) for item in items]
    return render(request, 'taller/item_list.html', {
        'section': 'items', 'rows': rows, 'kinds': list(ITEM_KINDS.items()), 'kind': kind if kind in ITEM_KINDS else '',
    })


def _item_page(request, form: ItemForm, item: Item | None):
    context = {'section': 'items', 'form': form, 'item': item}
    if item is not None:
        offers = list(ShopItem.objects.filter(item=item).select_related('shop__place').order_by('shop__name'))
        carried = _inventory().filter(item=item).count()
        context.update(offers=offers, carried=carried, worn=_inventory().filter(item=item, equipped=True).count(),
                       blockers=delete_blockers(item, offers, carried))
    return render(request, 'taller/item_form.html', context)


def _item_form(request, form: ItemForm, item: Item | None):
    if request.method == 'POST' and form.is_valid() and (saved := save_form(form)):
        messages.success(request, _('Guardado: %(item)s.') % {'item': saved.display_name})
        return redirect('taller:item_edit', slug=saved.slug)
    return _item_page(request, form, as_saved(item))


@taller_view('world.add_item')
def item_create(request):
    kind = request.GET.get('tipo', '')
    form = ItemForm(posted(request), initial={'kind': kind} if kind in ITEM_KINDS else {}, label_suffix='')
    return _item_form(request, form, None)


@taller_view('world.change_item')
def item_edit(request, slug):
    item = get_object_or_404(Item.objects.select_related('image'), slug=slug)
    return _item_form(request, ItemForm(posted(request), instance=item, label_suffix=''), item)


@taller_view('world.delete_item')
@require_POST
def item_delete(request, slug):
    item = get_object_or_404(Item, slug=slug)
    offers = list(ShopItem.objects.filter(item=item))
    blockers = delete_blockers(item, offers, _inventory().filter(item=item).count())
    if blockers:
        messages.error(request, ' '.join(blockers))
        return redirect('taller:item_edit', slug=item.slug)
    name = item.display_name
    try:
        item.delete()
    except ProtectedError:  # alguien lo ha cogido o lo ha puesto a la venta justo ahora
        messages.error(request, _('Ahora mismo se usa: no se ha borrado.'))
        return redirect('taller:item_edit', slug=item.slug)
    messages.success(request, _('Objeto borrado: %(item)s.') % {'item': name})
    return redirect('taller:item_list')
