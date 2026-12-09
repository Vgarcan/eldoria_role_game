from django.urls import path

from . import views

app_name = 'accounts'

urlpatterns = [
    path('', views.profile, name='profile'),
    path('ajustes/', views.profile_settings, name='settings'),
]
