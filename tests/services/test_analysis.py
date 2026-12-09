from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

import pytest

from route_analysis.clients.open_meteo import (
    OpenMeteoRequestError,
)
from route_analysis.clients.tomtom_normalizer import (
    TomTomNormalizationError,
)
from route_analysis.domain.route import RouteCheckpoint
from route_analysis.domain.route_recommendation import (
    RecommendationStatus,
    RouteRecommendation,
)
from route_analysis.domain.weather import WeatherNormalizationError
from route_analysis.services.analysis import (
    RouteAnalysisService,
    WeatherProviderStatus,
)


DEPARTURE_TIME = datetime(
    2026, 12, 10, 8, 0, tzinfo=timezone.utc
)

ORIGIN = {
    "name": "Lagos, Nigeria",
    "latitude": 6.5244,
    "longitude": 3.3792,
}

DESTINATION = {
    "name": "Ibadan, Nigeria",
    "latitude": 7.3775,
    "longitude": 3.947,
}

REQUEST_DATA = {
    "origin": ORIGIN,
    "destination": DESTINATION,
    "departure_time": DEPARTURE_TIME,
    "load_weight_lbs": 35_000,
    "sampling_interval_miles": 25,
}


def make_checkpoints() -> tuple[RouteCheckpoint, ...]:
    """Build a small valid checkpoint sequence for service tests."""

    return (
        RouteCheckpoint(
            checkpoint_index=0,
            distance_in_meters=0,
            latitude=6.5244,
            longitude=3.3792,
            travel_time_in_seconds=0,
            estimated_arrival_time=DEPARTURE_TIME,
        ),
        RouteCheckpoint(
            checkpoint_index=1,
            distance_in_meters=40_000,
            latitude=7.3775,
            longitude=3.947,
            travel_time_in_seconds=3600,
            estimated_arrival_time=DEPARTURE_TIME + timedelta(hours=1),
        ),
    )


def make_service(
    *,
    weather_responses=None,
    weather_error=None,
):
    """Create the service with fake provider clients."""

    tomtom_client = MagicMock()
    tomtom_client.calculate_routes.return_value = {
        "routes": [
            {"route": "first"},
            {"route": "second"},
        ]
    }

    open_meteo_client = MagicMock()

    if weather_error is not None:
        open_meteo_client.fetch_forecasts.side_effect = weather_error
    else:
        default_weather_response = {
            "hourly": {
                "time": ["2026-12-10T08:00"],
            }
        }

        open_meteo_client.fetch_forecasts.return_value = (
            weather_responses
            if weather_responses is not None
            else [
                default_weather_response,
                default_weather_response,
            ]
        )

    return (
        RouteAnalysisService(
            tomtom_client=tomtom_client,
            open_meteo_client=open_meteo_client,
        ),
        tomtom_client,
        open_meteo_client,
    )


def configure_domain_mocks():
    """Patch domain operations to focus these tests on orchestration."""

    normalized_route = SimpleNamespace(
        travel_time_in_seconds=3600,
    )
    checkpoints = make_checkpoints()

    weather_sample = MagicMock(name="hourly-weather")
    arrival_assessment = MagicMock(name="arrival-assessment")
    risk_analysis = MagicMock(name="risk-analysis")

    checkpoint_forecast = SimpleNamespace(
        arrival_assessment=arrival_assessment,
    )

    recommendation = RouteRecommendation(
        status=RecommendationStatus.RECOMMENDED,
        recommended_route_id="route-1",
    )

    patches = [
        patch(
            "route_analysis.services.analysis.normalize_tomtom_route",
            return_value=normalized_route,
        ),
        patch(
            "route_analysis.services.analysis.generate_route_checkpoints",
            return_value=checkpoints,
        ),
        patch(
            "route_analysis.services.analysis.normalize_open_meteo_forecast",
            return_value=(weather_sample,),
        ),
        patch(
            "route_analysis.services.analysis.match_checkpoint_forecasts",
            return_value=checkpoint_forecast,
        ),
        patch(
            "route_analysis.services.analysis.analyze_route_risk",
            return_value=risk_analysis,
        ),
        patch(
            "route_analysis.services.analysis.recommend_route",
            return_value=recommendation,
        ),
    ]

    started_patches = [item.start() for item in patches]

    return {
        "patches": patches,
        "normalize_route": started_patches[0],
        "generate_checkpoints": started_patches[1],
        "normalize_weather": started_patches[2],
        "match_forecasts": started_patches[3],
        "analyze_risk": started_patches[4],
        "recommend": started_patches[5],
        "checkpoints": checkpoints,
        "weather_sample": weather_sample,
        "arrival_assessment": arrival_assessment,
        "risk_analysis": risk_analysis,
        "recommendation": recommendation,
    }


def stop_domain_mocks(mocks):
    for item in mocks["patches"]:
        item.stop()


def test_analyze_orchestrates_routes_weather_risk_and_recommendation():
    service, tomtom_client, open_meteo_client = make_service()
    mocks = configure_domain_mocks()

    try:
        result = service.analyze(REQUEST_DATA)

        # TomTom receives the validated request values.
        tomtom_client.calculate_routes.assert_called_once_with(
            origin_latitude=ORIGIN["latitude"],
            origin_longitude=ORIGIN["longitude"],
            destination_latitude=DESTINATION["latitude"],
            destination_longitude=DESTINATION["longitude"],
            departure_time=DEPARTURE_TIME,
        )

        # Both routes are normalized and receive checkpoints.
        assert mocks["normalize_route"].call_count == 2
        assert mocks["generate_checkpoints"].call_count == 2

        # The two routes share the same coordinates, so only two
        # unique locations are sent to Open-Meteo.
        open_meteo_client.fetch_forecasts.assert_called_once()
        fetched_locations = (
            open_meteo_client.fetch_forecasts.call_args.kwargs["locations"]
        )
        assert len(fetched_locations) == 2

        # Both routes are analyzed.
        assert len(result.routes) == 2
        assert result.routes[0].route_id == "route-1"
        assert result.routes[1].route_id == "route-2"

        assert all(
            len(route.checkpoints) == 2
            for route in result.routes
        )

        assert all(
            len(route.checkpoint_forecasts) == 2
            for route in result.routes
        )

        assert all(
            route.risk_analysis is mocks["risk_analysis"]
            for route in result.routes
        )

        assert result.recommendation is mocks["recommendation"]
        assert (
            result.weather_provider_status
            == WeatherProviderStatus.AVAILABLE
        )

    finally:
        stop_domain_mocks(mocks)


def test_analyze_does_not_recommend_when_weather_request_fails():
    service, _, open_meteo_client = make_service(
        weather_error=OpenMeteoRequestError("Provider unavailable."),
    )
    mocks = configure_domain_mocks()

    try:
        result = service.analyze(REQUEST_DATA)

        assert len(result.routes) == 2

        assert (
            result.weather_provider_status
            == WeatherProviderStatus.REQUEST_FAILED
        )

        # Every checkpoint receives an empty weather sequence.
        assert mocks["match_forecasts"].call_count == 4

        for forecast_call in mocks["match_forecasts"].call_args_list:
            assert forecast_call.kwargs["hourly_weather"] == ()

        # Recommendation still runs. The domain recommendation logic
        # determines that the data is insufficient.
        assert mocks["recommend"].called

        open_meteo_client.fetch_forecasts.assert_called_once()

    finally:
        stop_domain_mocks(mocks)


def test_analyze_marks_invalid_location_weather_without_losing_routes():
    service, _, _ = make_service()
    mocks = configure_domain_mocks()

    mocks["normalize_weather"].side_effect = WeatherNormalizationError(
        "Invalid hourly data."
    )

    try:
        result = service.analyze(REQUEST_DATA)

        assert len(result.routes) == 2

        assert (
            result.weather_provider_status
            == WeatherProviderStatus.INVALID_DATA
        )

        for forecast_call in mocks["match_forecasts"].call_args_list:
            assert forecast_call.kwargs["hourly_weather"] == ()

    finally:
        stop_domain_mocks(mocks)


def test_analyze_uses_correct_forecast_window():
    service, _, open_meteo_client = make_service()
    mocks = configure_domain_mocks()

    try:
        service.analyze(REQUEST_DATA)

        fetch_kwargs = open_meteo_client.fetch_forecasts.call_args.kwargs

        assert fetch_kwargs["start_time"] == DEPARTURE_TIME
        assert fetch_kwargs["end_time"] == (
            DEPARTURE_TIME + timedelta(hours=49)
        )

    finally:
        stop_domain_mocks(mocks)


def test_analyze_passes_cargo_weight_to_checkpoint_matching():
    service, _, _ = make_service()
    mocks = configure_domain_mocks()

    try:
        service.analyze(REQUEST_DATA)

        assert mocks["match_forecasts"].call_count == 4

        for forecast_call in mocks["match_forecasts"].call_args_list:
            assert forecast_call.kwargs["load_weight_lbs"] == 35_000

    finally:
        stop_domain_mocks(mocks)


def test_analyze_converts_invalid_checkpoint_geometry_to_normalization_error():
    service, _, _ = make_service()
    mocks = configure_domain_mocks()

    mocks["generate_checkpoints"].side_effect = ValueError(
        "Progress data does not cover the complete route geometry."
    )

    try:
        with pytest.raises(
            TomTomNormalizationError,
            match="could not be converted into valid checkpoints",
        ):
            service.analyze(REQUEST_DATA)

        mocks["normalize_route"].assert_called_once()
        mocks["generate_checkpoints"].assert_called_once()

    finally:
        stop_domain_mocks(mocks)
