from django.urls import path

from route_analysis.api.views import analyze_route, health_check

urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("routes/analyze/", analyze_route, name="analyze-route"),
]
