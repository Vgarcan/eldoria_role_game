from django.urls import path

from . import views

app_name = 'main'

urlpatterns = [
    path('', views.landing, name='landing'),
    path('idioma/', views.set_language, name='set_language'),
    path('salud/', views.health, name='health'),
    path('paso/', views.turnstile_pass, name='turnstile_pass'),  # la entrada (Turnstile)
    path('licencia/', views.ogl_license, name='license'),
]
