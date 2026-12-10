"""Taller del autor: crear y ajustar el contenido del mundo desde la web (docs/mundo.md, §12), y vigilar
el juego (`game.py`).

Una sección por archivo. Las reglas del contenido son las del modelo; los permisos, los de
`taller/access.py`.
"""
from .assets import asset_create, asset_delete, asset_edit, asset_list
from .game import game_status
from .home import home
from .items import item_create, item_delete, item_edit, item_list
from .places import place_create, place_delete, place_edit, place_list, route_create, route_delete, route_edit
from .scenarios import scenario_create, scenario_delete, scenario_edit, scenario_list
from .shops import article_create, article_delete, article_edit, shop_create, shop_delete, shop_edit, shop_list

__all__ = [
    'home',
    'place_list', 'place_create', 'place_edit', 'place_delete', 'route_create', 'route_edit', 'route_delete',
    'asset_list', 'asset_create', 'asset_edit', 'asset_delete',
    'item_list', 'item_create', 'item_edit', 'item_delete',
    'shop_list', 'shop_create', 'shop_edit', 'shop_delete', 'article_create', 'article_edit', 'article_delete',
    'scenario_list', 'scenario_create', 'scenario_edit', 'scenario_delete',
    'game_status',
]
