"""Inicio del taller: cuánto hay de cada cosa y lo pendiente de revisar."""
from django.shortcuts import render

from world.models import Asset, Item, Place, Route, Scenario, Shop

from ..access import taller_view
from ..review import pending_reviews

SHOWN_PER_REVIEW = 6


@taller_view()
def home(request):
    counts = {
        'places': Place.objects.count(), 'routes': Route.objects.count(), 'assets': Asset.objects.count(),
        'items': Item.objects.count(), 'shops': Shop.objects.count(), 'scenarios': Scenario.objects.count(),
    }
    reviews = [(review, review.entries[:SHOWN_PER_REVIEW], len(review.entries) - SHOWN_PER_REVIEW)
               for review in pending_reviews(request.user)]
    return render(request, 'taller/home.html', {'section': 'home', 'counts': counts, 'reviews': reviews})
