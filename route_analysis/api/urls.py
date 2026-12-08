from django.urls import path

from route_analysis.api.views import health_check

urlpatterns = [
  path("health/", health_check, name="health-check"),
]
