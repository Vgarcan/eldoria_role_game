from django import forms
from django.contrib import admin

from .models import AIInvocation, Campaign, Foe, Hero, InventoryItem, Purchase, Turn


class HeroInline(admin.StackedInline):
    """El héroe de la partida: es obligatorio (una partida sin héroe no se puede jugar). Lo que lleva
    puesto no se edita aquí: lo dice su inventario, que solo cambian las acciones del juego."""

    model = Hero
    can_delete = False
    min_num = max_num = 1
    validate_min = True
    exclude = ('initiative',)  # la del combate en curso: la lleva el motor


class FoeInline(admin.TabularInline):
    model = Foe
    extra = 0
    exclude = ('initiative',)


class CampaignAdminForm(forms.ModelForm):
    """Guarda la revisión que se veía al abrir la ficha. Al guardar se bloquea la partida (hasta el
    final de la transacción del admin, que incluye héroe y enemigos) y, si entretanto se ha jugado
    un turno, se avisa en vez de pisarlo con datos viejos (B11)."""

    seen_revision = forms.IntegerField(widget=forms.HiddenInput, required=False)

    class Meta:
        model = Campaign
        fields = ('owner', 'title', 'scenario', 'place')  # revisión y tiempo de juego: los lleva el motor

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields['seen_revision'].initial = self.instance.revision

    def clean(self):
        data = super().clean()
        if self.instance.pk:
            current = Campaign.objects.select_for_update().values_list('revision', flat=True).get(pk=self.instance.pk)
            if data.get('seen_revision') != current:
                raise forms.ValidationError(
                    'Se ha jugado en esta partida mientras la editabas. Recarga la página y vuelve a hacer '
                    'los cambios.')
            self.instance.revision = current
        return data


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    form = CampaignAdminForm
    list_display = ('title', 'owner', 'scenario', 'place', 'revision', 'updated_at')
    list_filter = ('scenario',)
    search_fields = ('title', 'owner__username', 'owner__email')
    autocomplete_fields = ('place',)
    readonly_fields = ('revision', 'elapsed_seconds')
    inlines = [HeroInline, FoeInline]

    def save_model(self, request, obj, form, change):
        """Un cambio hecho a mano también cambia el estado: sube la revisión, para que una pantalla
        abierta antes no pueda actuar sobre lo que ya no es (como tras un turno)."""
        if change:
            obj.revision += 1
        super().save_model(request, obj, form, change)


class ReadOnlyAdmin(admin.ModelAdmin):
    """Solo para consultar. Lo cambian las acciones del juego, que pasan por el motor: a mano se
    podrían dejar dos armaduras puestas, y el motor rechazaría el siguiente turno."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(InventoryItem)
class InventoryItemAdmin(ReadOnlyAdmin):
    list_display = ('hero', 'item', 'quantity', 'equipped')
    list_filter = ('equipped', 'item__kind')
    search_fields = ('hero__name', 'item__name', 'item__slug')
    list_select_related = ('hero', 'item')


@admin.register(Purchase)
class PurchaseAdmin(ReadOnlyAdmin):
    list_display = ('campaign', 'offer', 'quantity')
    search_fields = ('campaign__title', 'offer__item__name', 'offer__shop__name')
    list_select_related = ('campaign', 'offer__item', 'offer__shop')


@admin.register(Turn)
class TurnAdmin(admin.ModelAdmin):
    list_display = ('id', 'campaign', 'source', 'status', 'revision_seen', 'revision_after', 'created_at')
    list_filter = ('status', 'source')
    readonly_fields = [f.name for f in Turn._meta.fields]


@admin.register(AIInvocation)
class AIInvocationAdmin(admin.ModelAdmin):
    list_display = ('id', 'kind', 'model', 'prompt_version', 'duration_ms', 'ok', 'created_at')
    list_filter = ('kind', 'model', 'ok')
    readonly_fields = [f.name for f in AIInvocation._meta.fields]
