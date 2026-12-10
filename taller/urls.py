from django.urls import path

from . import views

app_name = 'taller'

urlpatterns = [
    path('', views.home, name='home'),
    path('lugares/', views.place_list, name='place_list'),
    path('lugares/nuevo/', views.place_create, name='place_create'),
    path('lugares/<slug:slug>/', views.place_edit, name='place_edit'),
    path('lugares/<slug:slug>/borrar/', views.place_delete, name='place_delete'),
    path('lugares/<slug:slug>/caminos/nuevo/', views.route_create, name='route_create'),
    path('caminos/<int:pk>/', views.route_edit, name='route_edit'),
    path('caminos/<int:pk>/borrar/', views.route_delete, name='route_delete'),
    path('imagenes/', views.asset_list, name='asset_list'),
    path('imagenes/nueva/', views.asset_create, name='asset_create'),
    path('imagenes/<int:pk>/', views.asset_edit, name='asset_edit'),
    path('imagenes/<int:pk>/borrar/', views.asset_delete, name='asset_delete'),
    path('objetos/', views.item_list, name='item_list'),
    path('objetos/nuevo/', views.item_create, name='item_create'),
    path('objetos/<slug:slug>/', views.item_edit, name='item_edit'),
    path('objetos/<slug:slug>/borrar/', views.item_delete, name='item_delete'),
    path('tiendas/', views.shop_list, name='shop_list'),
    path('tiendas/nueva/', views.shop_create, name='shop_create'),
    path('tiendas/<slug:slug>/', views.shop_edit, name='shop_edit'),
    path('tiendas/<slug:slug>/borrar/', views.shop_delete, name='shop_delete'),
    path('tiendas/<slug:slug>/articulos/nuevo/', views.article_create, name='article_create'),
    path('articulos/<int:pk>/', views.article_edit, name='article_edit'),
    path('articulos/<int:pk>/borrar/', views.article_delete, name='article_delete'),
    path('escenarios/', views.scenario_list, name='scenario_list'),
    path('escenarios/nuevo/', views.scenario_create, name='scenario_create'),
    path('escenarios/<slug:slug>/', views.scenario_edit, name='scenario_edit'),
    path('escenarios/<slug:slug>/borrar/', views.scenario_delete, name='scenario_delete'),
    path('juego/', views.game_status, name='game_status'),
]
