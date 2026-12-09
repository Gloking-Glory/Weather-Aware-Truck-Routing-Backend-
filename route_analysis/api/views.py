import logging

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from route_analysis.api.response_mapping import (
    serialize_route_analysis_result,
)
from route_analysis.api.serializers import RouteAnalysisRequestSerializer
from route_analysis.clients.open_meteo import (
    OpenMeteoClient,
    OpenMeteoConfigurationError,
)
from route_analysis.clients.tomtom import (
    TomTomConfigurationError,
    TomTomRequestError,
    TomTomResponseError,
    TomTomRoutingClient,
)
from route_analysis.clients.tomtom_normalizer import TomTomNormalizationError
from route_analysis.services.analysis import RouteAnalysisService


logger = logging.getLogger(__name__)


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

    try:
        with (
            TomTomRoutingClient(api_key=settings.TOMTOM_API_KEY) as tomtom_client,
            OpenMeteoClient() as open_meteo_client,
        ):
            service = RouteAnalysisService(
                tomtom_client=tomtom_client,
                open_meteo_client=open_meteo_client,
            )

            result = service.analyze(serializer.validated_data)

        response_data = serialize_route_analysis_result(result)

        return Response(response_data, status=status.HTTP_200_OK)

    except (
        TomTomConfigurationError,
        OpenMeteoConfigurationError,
    ):
        logger.exception(
            "Route analysis failed due to provider configuration."
        )

        return Response(
            {
                "detail": (
                    "Route analysis is temporarily unavailable. "
                    "Please try again."
                )
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    except (
        TomTomRequestError,
        TomTomResponseError,
        TomTomNormalizationError,
    ):
        logger.exception(
            "Route analysis failed during TomTom processing."
        )

        return Response(
            {
                "detail": (
                    "Route analysis is temporarily unavailable. "
                    "Please try again."
                )
            },
            status=status.HTTP_502_BAD_GATEWAY,
        )
