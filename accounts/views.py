from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import translation
from django.utils.translation import gettext as _

from engine.catalog import CLASSES
from game.models import Campaign
from main.language import remember_language

from .forms import ProfileSettingsForm
from .stats import player_stats


@login_required
def profile(request):
    stats = player_stats(request.user)
    favourite = CLASSES.get(stats.favourite_class)
    return render(request, 'accounts/profile.html', {
        'stats': stats,
        'favourite_class': _(favourite.name) if favourite else '',
        'recent': Campaign.objects.filter(owner=request.user, hero__isnull=False).select_related('hero')[:3],
    })


@login_required
def profile_settings(request):
    form = ProfileSettingsForm(request.POST or None, request.FILES or None, instance=request.user)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        # El aviso se escribe ya en el idioma nuevo.
        with translation.override(user.language):
            messages.success(request, _('Ajustes guardados.'))
        return remember_language(redirect('accounts:profile'), user.language)
    return render(request, 'accounts/profile_settings.html', {'form': form})
