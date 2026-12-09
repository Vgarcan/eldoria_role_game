from django.contrib import admin

from .models import AIInvocation, Campaign, Foe, Hero, InventoryItem, Purchase, Turn


class HeroInline(admin.StackedInline):
    model = Hero
    can_delete = False


class FoeInline(admin.TabularInline):
    model = Foe
    extra = 0


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ('title', 'owner', 'scenario', 'place', 'revision', 'updated_at')
    list_filter = ('scenario',)
    search_fields = ('title', 'owner__username', 'owner__email')
    autocomplete_fields = ('place',)
    inlines = [HeroInline, FoeInline]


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
