"""Biblioteca de imágenes: subir, ajustar y borrar las que no se usan."""
from django.contrib import messages
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from world.forms import ASSET_KINDS, AssetEditForm, AssetForm
from world.models import Asset

from ..access import taller_view
from .common import as_saved, posted, save_form


@taller_view('world.view_asset')
def asset_list(request):
    kinds = dict(ASSET_KINDS)
    kind = request.GET.get('tipo', '')
    assets = Asset.objects.order_by('title')
    if kind in kinds:
        assets = assets.filter(kind=kind)
    return render(request, 'taller/asset_list.html', {
        'section': 'assets', 'assets': assets, 'kinds': ASSET_KINDS, 'kind': kind if kind in kinds else '',
    })


@taller_view('world.add_asset')
def asset_create(request):
    form = AssetForm(posted(request), request.FILES if request.method == 'POST' else None,
                     initial={'kind': request.GET.get('tipo', Asset.Kind.ILLUSTRATION)}, label_suffix='')
    if request.method == 'POST' and form.is_valid() and (asset := save_form(form)):
        messages.success(request, _('Imagen subida: %(title)s.') % {'title': asset.title})
        return redirect('taller:asset_edit', pk=asset.pk)
    return render(request, 'taller/asset_form.html', {'section': 'assets', 'form': form, 'asset': None})


@taller_view('world.change_asset')
def asset_edit(request, pk):
    asset = get_object_or_404(Asset, pk=pk)
    form = AssetEditForm(posted(request), instance=asset, label_suffix='')
    if request.method == 'POST' and form.is_valid() and save_form(form):
        messages.success(request, _('Guardado: %(title)s.') % {'title': asset.title})
        return redirect('taller:asset_edit', pk=asset.pk)
    asset = as_saved(asset)
    return render(request, 'taller/asset_form.html', {
        'section': 'assets', 'form': form, 'asset': asset, 'uses': asset.uses(),
    })


@taller_view('world.delete_asset')
@require_POST
def asset_delete(request, pk):
    """Solo se borra una imagen que no se usa: si no, los lugares y objetos se quedarían sin ella
    sin que nadie se diera cuenta."""
    asset = get_object_or_404(Asset, pk=pk)
    if asset.in_use:
        messages.error(request, _('Esta imagen se usa: quítasela antes a quien la tenga.'))
        return redirect('taller:asset_edit', pk=asset.pk)
    title, name = asset.title, asset.file.name
    try:
        asset.delete()
    except ProtectedError:  # por si algún día otro modelo la protege
        messages.error(request, _('Esta imagen se usa: quítasela antes a quien la tenga.'))
        return redirect('taller:asset_edit', pk=asset.pk)
    if name:
        asset.file.storage.delete(name)
    messages.success(request, _('Imagen borrada: %(title)s.') % {'title': title})
    return redirect('taller:asset_list')
