"""Puente entre la partida y el contenido del mundo (app `world`).

Lugar de inicio, pack de inicio, lo que el motor necesita saber del sitio (caminos y
comerciante) y cómo se guarda lo que cambia una acción del mundo. Las reglas no están
aquí: las decide el motor (engine/actions.py).
"""
from __future__ import annotations

import logging

from django.db.models import F

from engine.actions import Intent, TurnOutcome
from engine.catalog import COMMON_PACK, STARTER_KITS, STARTER_PACKS
from engine.state import Carried, Exit, Offer, Surroundings
from world.models import Item, Place, Scenario, Shop, ShopItem

from .models import Campaign, Hero, InventoryItem, Purchase

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------ Inicio
def start_place(scenario: str) -> Place | None:
    found = Scenario.objects.filter(slug=scenario).select_related('start').first()
    return found.start if found else None


def ensure_place(campaign: Campaign) -> None:
    """Una partida sin lugar empieza en el de su escenario en cuanto el escenario exista
    (las creadas antes de que hubiera lugares, o antes de crear el escenario)."""
    if campaign.place_id is not None:
        return
    place = start_place(campaign.scenario)
    if place is not None and Campaign.objects.filter(pk=campaign.pk, place__isnull=True).update(place=place):
        campaign.place = place


def give_starting_pack(hero: Hero) -> None:
    """Inventario del pack de inicio del manual: lo de su clase y lo común, con lo de
    `STARTER_KITS` puesto. El dinero (2d10 mo) lo tira quien crea el héroe.

    Lo que lleva puesto sale de aquí: si falta en el catálogo un objeto del pack, el héroe empieza
    sin él (el admin no deja cambiar la clave ni borrar los objetos de los packs).
    """
    kit = STARTER_KITS[hero.hero_class]
    quantities: dict[str, int] = {}
    for slug, quantity in (*STARTER_PACKS[hero.hero_class], *COMMON_PACK):
        quantities[slug] = quantities.get(slug, 0) + quantity
    items = Item.objects.in_bulk(list(quantities), field_name='slug')
    if missing := sorted(set(quantities) - set(items)):
        logger.error('Faltan objetos del pack de inicio en el catálogo: %s', ', '.join(missing))
    equipped = set()
    for slot, base in (('armor', kit.armor), ('shield', kit.shield), ('weapon', kit.weapon)):
        match = next((slug for slug, item in items.items() if item.kind == slot and item.base == base), None)
        if base and match:
            equipped.add(match)
    InventoryItem.objects.bulk_create(
        InventoryItem(hero=hero, item=items[slug], quantity=quantity, equipped=slug in equipped)
        for slug, quantity in quantities.items() if slug in items)
    hero.forget_loadout()


# ------------------------------------------------------- Lo que ve el motor
def surroundings(campaign: Campaign, intent: Intent) -> Surroundings:
    """Caminos que salen del lugar actual o, al comerciar, lo que vende el comerciante si está
    AQUÍ (con las existencias que le quedan en esta partida). Fuera de eso, nada."""
    place = campaign.place
    if place is None:
        return Surroundings()
    if intent.action == 'move':
        return Surroundings(exits=tuple(Exit(p.slug, minutes) for p, minutes in place.exits()))
    if intent.action in ('buy', 'sell'):
        shop = Shop.objects.filter(slug=intent.shop_id, place=place).first()
        if shop is None:
            return Surroundings()
        bought = dict(Purchase.objects.filter(campaign=campaign, offer__shop=shop).values_list('offer_id', 'quantity'))
        offers = tuple(
            Offer(row.item.slug, row.item.spec, row.unit_price,
                  None if row.stock is None else max(row.stock - bought.get(row.pk, 0), 0))
            for row in shop.stock.select_related('item'))
        return Surroundings(offers=offers, buys=shop.buys)
    return Surroundings()


def remaining_stock(campaign: Campaign, shop: Shop) -> dict[int, int | None]:
    """Existencias que le quedan a esta partida de cada artículo (None = sin límite)."""
    bought = dict(Purchase.objects.filter(campaign=campaign, offer__shop=shop).values_list('offer_id', 'quantity'))
    return {row.pk: None if row.stock is None else max(row.stock - bought.get(row.pk, 0), 0)
            for row in shop.stock.all()}


# ------------------------------------------------------ Guardar el resultado
def apply_world_outcome(campaign: Campaign, hero: Hero, inventory: dict[str, InventoryItem],
                        outcome: TurnOutcome, intent: Intent) -> list[str]:
    """Guarda lo que cambia una acción del mundo. Devuelve los campos del héroe que hay que guardar
    (el héroe y la partida los guarda quien llama, dentro de la misma transacción).

    Lo que lleva puesto va en los objetos (`items`): `outcome.loadout` no se guarda aparte.
    """
    changed = []
    if outcome.money is not None:
        hero.money = outcome.money
        changed.append('money')
    if outcome.items is not None:
        _sync_inventory(hero, inventory, outcome.items)
        hero.forget_loadout()
    if outcome.place is not None:
        campaign.place = Place.objects.get(slug=outcome.place)
    for ref, quantity in outcome.bought:
        offer = ShopItem.objects.get(shop__slug=intent.shop_id, item__slug=ref)
        purchase, _ = Purchase.objects.get_or_create(campaign=campaign, offer=offer)
        Purchase.objects.filter(pk=purchase.pk).update(quantity=F('quantity') + quantity)
    return changed


def _sync_inventory(hero: Hero, inventory: dict[str, InventoryItem], carried: tuple[Carried, ...]) -> None:
    after = {c.ref: c for c in carried}
    for slug, row in inventory.items():
        new = after.get(slug)
        if new is None:
            row.delete()
        elif (row.quantity, row.equipped) != (new.quantity, new.equipped):
            row.quantity, row.equipped = new.quantity, new.equipped
            row.save(update_fields=['quantity', 'equipped'])
    added = [slug for slug in after if slug not in inventory]
    items = Item.objects.in_bulk(added, field_name='slug')
    InventoryItem.objects.bulk_create(
        InventoryItem(hero=hero, item=items[slug], quantity=after[slug].quantity, equipped=after[slug].equipped)
        for slug in added)


# ------------------------------------------------------------------ Nombres
def place_names(slugs, language: str) -> dict[str, str]:
    return {p.slug: p.name_in(language) for p in Place.objects.filter(slug__in=set(slugs))}


def item_names(slugs, language: str) -> dict[str, str]:
    return {i.slug: i.name_in(language) for i in Item.objects.filter(slug__in=set(slugs))}
