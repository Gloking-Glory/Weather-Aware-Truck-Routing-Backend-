from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from route_analysis.api.serializers import (
    RouteAnalysisRequestSerializer,
)


@api_view(["GET"])
def health_check(_request):
    return Response(
        {
            "status": "healthy",
            "service": "weather-aware-truck-routing",
        }
    )


@api_view(["POST"])
def analyze_route(request):
    serializer = RouteAnalysisRequestSerializer(data=request.data)

    if not serializer.is_valid():
        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(
        {
            "detail": "Route analysis is not implemented yet."
        },
        status=status.HTTP_501_NOT_IMPLEMENTED,
    )
