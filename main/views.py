"""Vistas generales del sitio: landing y páginas públicas."""
from django.shortcuts import render


def landing(request):
    return render(request, 'main/landing.html')
