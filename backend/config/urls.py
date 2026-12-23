from django.urls import path
from drf_spectacular.views import SpectacularAPIView

from trips.http import views

urlpatterns = [
    path("api/health", views.HealthView.as_view(), name="health"),
    path("api/places", views.PlacesView.as_view(), name="places"),
    path("api/trips/plan", views.PlanTripView.as_view(), name="plan-trip"),
    path("api/schema", SpectacularAPIView.as_view(), name="schema"),
]
handler404 = "trips.http.errors.not_found"
handler500 = "trips.http.errors.server_error"
