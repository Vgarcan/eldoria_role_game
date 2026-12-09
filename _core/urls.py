"""URL configuration for _core project."""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('allauth.urls')),
    path('partidas/', include('game.urls')),
    path('', include('main.urls')),
]
