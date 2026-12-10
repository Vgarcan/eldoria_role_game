"""Administración del contenido del mundo. Lo normal es editarlo en el Taller del autor (`/taller/`);
el admin queda para casos raros. Las reglas son las mismas: están en el modelo."""
from django.contrib import admin
from django.utils.html import format_html, format_html_join

from engine.economy import coins

from .forms import AssetForm
from .maps import map_view
from .models import Asset, Item, Place, Route, Scenario, Shop, ShopItem


def money(copper: int) -> str:
    gold, silver, copper = coins(copper)
    return ' '.join(f'{n} {unit}' for n, unit in ((gold, 'mo'), (silver, 'mp'), (copper, 'mc')) if n) or '0 mc'


@admin.register(Asset)
class AssetAdmin(admin.ModelAdmin):
    form = AssetForm  # el archivo se valida y se recodifica como en el taller
    list_display = ('title', 'kind', 'size', 'preview')
    list_filter = ('kind',)
    search_fields = ('title', 'credit')
    readonly_fields = ('size', 'preview')

    @admin.display(description='tamaño')
    def size(self, asset):
        return f'{asset.width} × {asset.height}' if asset.width else '—'

    @admin.display(description='vista previa')
    def preview(self, asset):
        if not asset.file:
            return '—'
        return format_html('<img src="{}" alt="" style="max-width:240px;max-height:120px">', asset.file.url)


class RouteInline(admin.TabularInline):
    model = Route
    fk_name = 'origin'
    extra = 0
    autocomplete_fields = ('destination',)
    verbose_name = 'camino que sale de aquí'
    verbose_name_plural = 'caminos que salen de aquí (también se pueden recorrer al revés)'


@admin.register(Place)
class PlaceAdmin(admin.ModelAdmin):
    list_display = ('name', 'kind', 'parent', 'slug', 'has_map', 'registered')
    list_filter = ('kind',)
    search_fields = ('name', 'name_en', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    autocomplete_fields = ('parent',)
    readonly_fields = ('map_preview',)
    inlines = [RouteInline]
    fieldsets = (
        (None, {'fields': ('name', 'slug', 'kind', 'parent', 'order')}),
        ('Textos', {'fields': ('description', 'name_en', 'description_en')}),
        ('Imágenes', {'fields': ('image', 'map')}),
        ('Zona en el mapa de fuera', {
            'description': 'Fracciones del ancho y del alto del mapa del lugar de fuera, de 0 a 1: '
                           'x e y son la esquina de arriba a la izquierda.',
            'fields': (('area_x', 'area_y', 'area_w', 'area_h'), 'map_preview'),
        }),
        ('Movimiento', {'fields': ('entry_minutes',)}),
    )

    def get_deleted_objects(self, objs, request):
        """Lo que impide borrar un lugar en el taller también lo impide aquí (tiendas, partidas que
        se quedarían sin salida…): sale como protegido."""
        deleted, counts, perms, protected = super().get_deleted_objects(objs, request)
        blockers = [f'{place}: {reason}' for place in objs for reason in place.delete_blockers()]
        return deleted, counts, perms, [*protected, *blockers]

    @admin.display(description='mapa propio', boolean=True)
    def has_map(self, place):
        return place.map_id is not None

    @admin.display(description='zona marcada', boolean=True)
    def registered(self, place):
        return place.has_area

    @admin.display(description='así se ve en el juego')
    def map_preview(self, place):
        view = map_view(place) if place.pk else None
        if view is None:
            return 'Sin mapa: marca la zona en el mapa del lugar de fuera, o dale un mapa propio.'
        stroke = max(view.box[2], view.box[3]) / 150
        rects = format_html_join(
            '', '<rect x="{}" y="{}" width="{}" height="{}" fill="none" stroke="{}" stroke-width="{}"/>',
            ((m.x, m.y, m.width, m.height, '#c0392b' if m.here else '#f1c40f', stroke) for m in view.markers))
        return format_html(
            '<svg viewBox="{}" style="width:360px;max-width:100%;border:1px solid #ccc">'
            '<image href="{}" width="{}" height="{}"/>{}</svg>',
            view.viewbox, view.url, view.width, view.height, rects)


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ('origin', 'destination', 'minutes')
    autocomplete_fields = ('origin', 'destination')
    search_fields = ('origin__name', 'destination__name')


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ('name', 'kind', 'base', 'price', 'slug')
    list_filter = ('kind',)
    search_fields = ('name', 'name_en', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    fields = ('name', 'slug', 'kind', 'base', 'value', 'image', 'description', 'name_en', 'description_en')

    @admin.display(description='valor', ordering='value')
    def price(self, item):
        return money(item.value)

    def get_deleted_objects(self, objs, request):
        """Los objetos de los packs de inicio no se borran: los héroes nuevos empezarían sin ellos.
        Salen como protegidos y el admin no deja borrarlos (ni uno a uno ni en bloque)."""
        deleted, counts, perms, protected = super().get_deleted_objects(objs, request)
        packs = [f'{item} (pack de inicio del manual)' for item in objs if item.in_starter_pack]
        return deleted, counts, perms, [*protected, *packs]


class ShopItemInline(admin.TabularInline):
    model = ShopItem
    extra = 1
    autocomplete_fields = ('item',)


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    list_display = ('name', 'place', 'buys', 'slug')
    search_fields = ('name', 'name_en', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    autocomplete_fields = ('place',)
    inlines = [ShopItemInline]


@admin.register(Scenario)
class ScenarioAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'start')
    autocomplete_fields = ('start',)

    def get_deleted_objects(self, objs, request):
        """Las partidas buscan su escenario por la clave: no se borra si alguna lo usa."""
        deleted, counts, perms, protected = super().get_deleted_objects(objs, request)
        blockers = [f'{scenario}: {reason}' for scenario in objs for reason in scenario.delete_blockers()]
        return deleted, counts, perms, [*protected, *blockers]
