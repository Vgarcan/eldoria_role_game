from django.urls import path

from . import views

app_name = 'game'

urlpatterns = [
    path('', views.campaign_list, name='campaign_list'),
    path('nueva/', views.campaign_create, name='campaign_create'),
    path('<int:pk>/', views.campaign_detail, name='campaign_detail'),
    path('<int:pk>/turno/', views.turn_submit, name='turn_submit'),
    path('<int:pk>/turno/<int:turn_pk>/narrar/', views.turn_narrate, name='turn_narrate'),
    path('<int:pk>/habilidades/', views.hero_skills, name='hero_skills'),
    path('<int:pk>/atributos/', views.hero_attributes, name='hero_attributes'),
    path('<int:pk>/accion/', views.world_action, name='world_action'),
    path('<int:pk>/tienda/<slug:shop>/', views.shop_detail, name='shop'),
]
