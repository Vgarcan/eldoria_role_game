"""URL configuration for _core project."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('allauth.urls')),
    path('perfil/', include('accounts.urls')),
    path('partidas/', include('game.urls')),
    path('taller/', include('taller.urls')),
    path('', include('main.urls')),
]

if settings.DEBUG:  # en producción, las fotos las sirve el servidor web
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
