from django.contrib import admin

from .models import AIInvocation, Campaign, Foe, Hero, Turn


class HeroInline(admin.StackedInline):
    model = Hero
    can_delete = False


class FoeInline(admin.TabularInline):
    model = Foe
    extra = 0


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ('title', 'owner', 'scenario', 'revision', 'updated_at')
    list_filter = ('scenario',)
    search_fields = ('title', 'owner__username', 'owner__email')
    inlines = [HeroInline, FoeInline]


@admin.register(Turn)
class TurnAdmin(admin.ModelAdmin):
    list_display = ('id', 'campaign', 'status', 'revision_seen', 'revision_after', 'created_at')
    list_filter = ('status',)
    readonly_fields = [f.name for f in Turn._meta.fields]


@admin.register(AIInvocation)
class AIInvocationAdmin(admin.ModelAdmin):
    list_display = ('id', 'kind', 'model', 'prompt_version', 'duration_ms', 'ok', 'created_at')
    list_filter = ('kind', 'model', 'ok')
    readonly_fields = [f.name for f in AIInvocation._meta.fields]
