from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.HealthView.as_view()),
    path("trips/analyze/", views.AnalyzeTripView.as_view()),
    path("locations/suggest/", views.LocationSuggestView.as_view()),
]
