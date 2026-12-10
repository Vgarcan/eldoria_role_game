"""Tiendas: dónde está cada comerciante, si compra, y lo que vende (sus artículos)."""
from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from engine.economy import sell_price
from world.models import Place, Shop, ShopItem

from ..access import taller_view
from ..forms import ShopForm, ShopItemEditForm, ShopItemForm
from .common import as_saved, back_to_panel, posted, save_form, split_messages

ARTICLES = 'articulos'  # el panel de lo que vende la tienda (y sus avisos)


@taller_view('world.view_shop')
def shop_list(request):
    shops = Shop.objects.select_related('place').annotate(articles=Count('stock')).order_by('name')
    return render(request, 'taller/shop_list.html', {'section': 'shops', 'shops': shops})


def article_edit_form(row: ShopItem, data=None) -> ShopItemEditForm:
    # Un formulario por artículo en la misma página: cada uno con sus propios id.
    return ShopItemEditForm(data, instance=row, auto_id=f'id_articulo_{row.pk}_%s', label_suffix='')


def _shop_page(request, form: ShopForm, shop: Shop | None, *, new_article: ShopItemForm | None = None,
               article_forms: dict[int, ShopItemEditForm] | None = None):
    """La ficha de la tienda. Si un artículo no se ha podido guardar, se vuelve a ella con su error."""
    rows = []
    if shop is not None:
        article_forms = article_forms or {}
        for row in shop.stock.select_related('item__image'):
            rows.append({'row': row, 'form': article_forms.get(row.pk) or article_edit_form(row),
                         'buys_for': sell_price(row.item.value)})
        new_article = new_article or ShopItemForm(shop=shop, label_suffix='')
    top_messages, panel_messages = split_messages(request, ARTICLES)
    return render(request, 'taller/shop_form.html', {
        'section': 'shops', 'form': form, 'shop': shop, 'rows': rows, 'new_article': new_article,
        'top_messages': top_messages, 'panel_messages': panel_messages,
    })


def _shop_form(request, form: ShopForm, shop: Shop | None):
    if request.method == 'POST' and form.is_valid() and (saved := save_form(form)):
        messages.success(request, _('Guardado: %(shop)s.') % {'shop': saved.display_name})
        return redirect('taller:shop_edit', slug=saved.slug)
    return _shop_page(request, form, as_saved(shop))


@taller_view('world.add_shop')
def shop_create(request):
    initial = {}
    if place := Place.objects.exclude(kind__in=Place.CONTAINERS).filter(slug=request.GET.get('lugar', '')).first():
        initial['place'] = place
    return _shop_form(request, ShopForm(posted(request), initial=initial, label_suffix=''), None)


@taller_view('world.change_shop')
def shop_edit(request, slug):
    shop = get_object_or_404(Shop.objects.select_related('place'), slug=slug)
    return _shop_form(request, ShopForm(posted(request), instance=shop, label_suffix=''), shop)


@taller_view('world.delete_shop')
@require_POST
def shop_delete(request, slug):
    """Cerrar una tienda: se van con ella sus artículos y lo comprado en ella en cada partida (solo
    cuenta para las existencias). Lo que los héroes ya compraron se lo quedan."""
    shop = get_object_or_404(Shop, slug=slug)
    name = shop.display_name
    shop.delete()
    messages.success(request, _('Tienda borrada: %(shop)s.') % {'shop': name})
    return redirect('taller:shop_list')


# ------------------------------------------------------------------------------- Artículos
def _back_to_articles(shop: Shop):
    return back_to_panel('taller:shop_edit', ARTICLES, slug=shop.slug)


def _shop_page_for_article(request, shop: Shop, **forms):
    return _shop_page(request, ShopForm(instance=shop, label_suffix=''), shop, **forms)


@taller_view('world.add_shopitem', 'world.change_shop')  # su error se ve en la ficha de la tienda
@require_POST
def article_create(request, slug):
    shop = get_object_or_404(Shop.objects.select_related('place'), slug=slug)
    form = ShopItemForm(request.POST, shop=shop, label_suffix='')
    if form.is_valid() and (row := save_form(form)):
        messages.success(request, _('A la venta: %(item)s.') % {'item': row.item.display_name}, extra_tags=ARTICLES)
        return _back_to_articles(shop)
    return _shop_page_for_article(request, shop, new_article=form)


@taller_view('world.change_shopitem', 'world.change_shop')
@require_POST
def article_edit(request, pk):
    row = get_object_or_404(ShopItem.objects.select_related('shop__place', 'item'), pk=pk)
    form = article_edit_form(row, request.POST)
    if form.is_valid() and save_form(form):
        messages.success(request, _('Guardado: %(item)s.') % {'item': row.item.display_name}, extra_tags=ARTICLES)
        return _back_to_articles(row.shop)
    return _shop_page_for_article(request, row.shop, article_forms={row.pk: form})


@taller_view('world.delete_shopitem', 'world.change_shop')
@require_POST
def article_delete(request, pk):
    """Dejar de vender algo. Lo comprado en cada partida se olvida: si se vuelve a poner a la venta,
    las existencias empiezan de nuevo."""
    row = get_object_or_404(ShopItem.objects.select_related('shop', 'item'), pk=pk)
    shop, name = row.shop, row.item.display_name
    row.delete()
    messages.success(request, _('Ya no se vende: %(item)s.') % {'item': name}, extra_tags=ARTICLES)
    return _back_to_articles(shop)
