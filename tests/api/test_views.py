from unittest.mock import MagicMock

import pytest
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient

from route_analysis.clients.open_meteo import (
    OpenMeteoConfigurationError,
)
from route_analysis.clients.tomtom import (
    TomTomConfigurationError,
    TomTomRequestError,
    TomTomResponseError,
)
from route_analysis.clients.tomtom_normalizer import TomTomNormalizationError


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def valid_route_request():
    return {
        "origin": {
            "name": "Lagos, Nigeria",
            "latitude": 6.5244,
            "longitude": 3.3792,
        },
        "destination": {
            "name": "Ibadan, Nigeria",
            "latitude": 7.3775,
            "longitude": 3.947,
        },
        "departure_time": "2026-12-10T08:00:00.000Z",
        "load_weight_lbs": 35000,
        "sampling_interval_miles": 25,
    }


def test_health_check_returns_healthy_status(api_client):
    response = api_client.get("/api/v1/health/")

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {
        "status": "healthy",
        "service": "weather-aware-truck-routing",
    }


def test_invalid_route_request_returns_400(api_client):
    response = api_client.post(
        "/api/v1/routes/analyze/",
        data={"origin": {}},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "origin" in response.data


@override_settings(TOMTOM_API_KEY="test-tomtom-api-key")
def test_valid_route_request_returns_analysis_result(
    api_client,
    valid_route_request,
    monkeypatch,
):
    from route_analysis.api import views

    tomtom_client = MagicMock()
    open_meteo_client = MagicMock()

    tomtom_context = MagicMock()
    tomtom_context.__enter__.return_value = tomtom_client

    open_meteo_context = MagicMock()
    open_meteo_context.__enter__.return_value = open_meteo_client

    tomtom_client_class = MagicMock(return_value=tomtom_context)
    open_meteo_client_class = MagicMock(return_value=open_meteo_context)

    analysis_result = object()

    service_instance = MagicMock()
    service_instance.analyze.return_value = analysis_result

    service_class = MagicMock(return_value=service_instance)

    mapped_response = {
        "analysis_status": "RECOMMENDED",
        "recommended_route_id": "route-1",
        "weather_provider_status": "AVAILABLE",
        "routes": [],
    }

    mapper = MagicMock(return_value=mapped_response)

    monkeypatch.setattr(
        views,
        "TomTomRoutingClient",
        tomtom_client_class,
    )
    monkeypatch.setattr(
        views,
        "OpenMeteoClient",
        open_meteo_client_class,
    )
    monkeypatch.setattr(
        views,
        "RouteAnalysisService",
        service_class,
    )
    monkeypatch.setattr(
        views,
        "serialize_route_analysis_result",
        mapper,
    )

    response = api_client.post(
        "/api/v1/routes/analyze/",
        data=valid_route_request,
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data == mapped_response

    tomtom_client_class.assert_called_once_with(
        api_key="test-tomtom-api-key",
    )
    open_meteo_client_class.assert_called_once_with()

    service_class.assert_called_once_with(
        tomtom_client=tomtom_client,
        open_meteo_client=open_meteo_client,
    )

    service_instance.analyze.assert_called_once()
    validated_data = service_instance.analyze.call_args.args[0]

    assert validated_data["origin"]["name"] == "Lagos, Nigeria"
    assert validated_data["destination"]["name"] == "Ibadan, Nigeria"
    assert validated_data["load_weight_lbs"] == 35000

    mapper.assert_called_once_with(analysis_result)

    tomtom_context.__exit__.assert_called_once()
    open_meteo_context.__exit__.assert_called_once()


@pytest.mark.parametrize(
    "provider_error",
    [
        TomTomRequestError("TomTom request failed"),
        TomTomResponseError("TomTom returned an invalid response"),
        TomTomNormalizationError("TomTom route data was invalid"),
    ],
)
@override_settings(TOMTOM_API_KEY="test-tomtom-api-key")
def test_tomtom_failures_return_502(
    api_client,
    valid_route_request,
    monkeypatch,
    provider_error,
):
    from route_analysis.api import views

    tomtom_client = MagicMock()
    open_meteo_client = MagicMock()

    tomtom_context = MagicMock()
    tomtom_context.__enter__.return_value = tomtom_client

    open_meteo_context = MagicMock()
    open_meteo_context.__enter__.return_value = open_meteo_client

    monkeypatch.setattr(
        views,
        "TomTomRoutingClient",
        MagicMock(return_value=tomtom_context),
    )
    monkeypatch.setattr(
        views,
        "OpenMeteoClient",
        MagicMock(return_value=open_meteo_context),
    )

    service_instance = MagicMock()
    service_instance.analyze.side_effect = provider_error

    monkeypatch.setattr(
        views,
        "RouteAnalysisService",
        MagicMock(return_value=service_instance),
    )

    response = api_client.post(
        "/api/v1/routes/analyze/",
        data=valid_route_request,
        format="json",
    )

    assert response.status_code == status.HTTP_502_BAD_GATEWAY
    assert response.data == {
        "detail": (
            "Route analysis is temporarily unavailable. "
            "Please try again."
        )
    }

    tomtom_context.__exit__.assert_called_once()
    open_meteo_context.__exit__.assert_called_once()


def test_route_analysis_rejects_get_request(api_client):
    response = api_client.get("/api/v1/routes/analyze/")

    assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

@pytest.mark.parametrize(
    ("client_name", "configuration_error"),
    [
        (
            "TomTomRoutingClient",
            TomTomConfigurationError(
                "TomTom API key is invalid."
            ),
        ),
        (
            "OpenMeteoClient",
            OpenMeteoConfigurationError(
                "Open-Meteo configuration is invalid."
            ),
        ),
    ],
)
@override_settings(TOMTOM_API_KEY="test-tomtom-api-key")
def test_provider_configuration_failures_return_503(
    api_client,
    valid_route_request,
    monkeypatch,
    client_name,
    configuration_error,
):
    from route_analysis.api import views

    tomtom_context = MagicMock()
    tomtom_context.__enter__.return_value = MagicMock()

    if client_name == "OpenMeteoClient":
        monkeypatch.setattr(
            views,
            "TomTomRoutingClient",
            MagicMock(return_value=tomtom_context),
        )

    client_factory = MagicMock(side_effect=configuration_error)

    monkeypatch.setattr(
        views,
        client_name,
        client_factory,
    )

    response = api_client.post(
        "/api/v1/routes/analyze/",
        data=valid_route_request,
        format="json",
    )

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE

    assert response.data == {
        "detail": (
            "Route analysis is temporarily unavailable. "
            "Please try again."
        )
    }

    assert str(configuration_error) not in str(response.data)

    if client_name == "OpenMeteoClient":
        tomtom_context.__exit__.assert_called_once()
