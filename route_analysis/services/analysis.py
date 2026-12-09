from dataclasses import dataclass
from datetime import timedelta
from enum import Enum
from typing import Any, Mapping

from route_analysis.clients.open_meteo import (
    OpenMeteoClient,
    OpenMeteoRequestError,
    OpenMeteoResponseError,
)
from route_analysis.clients.tomtom import TomTomRoutingClient
from route_analysis.clients.tomtom_normalizer import (
    TomTomNormalizationError,
    normalize_tomtom_route,
)
from route_analysis.domain.forecast import (
    CheckpointForecast,
    match_checkpoint_forecasts,
)
from route_analysis.domain.route import (
    NormalizedRoute,
    RouteCheckpoint,
    RouteCoordinate,
)
from route_analysis.domain.route_geometry import generate_route_checkpoints
from route_analysis.domain.route_recommendation import (
    RouteRecommendation,
    RouteRecommendationCandidate,
    recommend_route,
)
from route_analysis.domain.route_risk import (
    RouteRiskAnalysis,
    analyze_route_risk,
)
from route_analysis.domain.weather import (
    HourlyWeather,
    WeatherNormalizationError,
    normalize_open_meteo_forecast,
)


class WeatherProviderStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    REQUEST_FAILED = "REQUEST_FAILED"
    RESPONSE_FAILED = "RESPONSE_FAILED"
    INVALID_DATA = "INVALID_DATA"


@dataclass(frozen=True)
class AnalyzedRoute:
    """All domain analysis results for one TomTom route."""

    route_id: str
    normalized_route: NormalizedRoute
    checkpoints: tuple[RouteCheckpoint, ...]
    checkpoint_forecasts: tuple[CheckpointForecast, ...]
    risk_analysis: RouteRiskAnalysis


@dataclass(frozen=True)
class RouteAnalysisResult:
    """Complete result returned by the route analysis service."""

    routes: tuple[AnalyzedRoute, ...]
    recommendation: RouteRecommendation
    weather_provider_status: WeatherProviderStatus


class RouteAnalysisService:
    """Orchestrate routing, weather, risk and route recommendation."""

    def __init__(
        self,
        tomtom_client: TomTomRoutingClient,
        open_meteo_client: OpenMeteoClient,
    ) -> None:
        self._tomtom_client = tomtom_client
        self._open_meteo_client = open_meteo_client

    def analyze(
        self,
        request_data: Mapping[str, Any],
    ) -> RouteAnalysisResult:
        """
        Analyze alternative routes for a validated API request.

        Request data is expected to come from the validated_data property
        of RouteAnalysisRequestSerializer.
        """

        origin = request_data["origin"]
        destination = request_data["destination"]
        departure_time = request_data["departure_time"]
        load_weight_lbs = request_data["load_weight_lbs"]
        sampling_interval_miles = request_data[
            "sampling_interval_miles"
        ]

        # 1. Ask TomTom for alternative truck routes.
        tomtom_response = self._tomtom_client.calculate_routes(
            origin_latitude=origin["latitude"],
            origin_longitude=origin["longitude"],
            destination_latitude=destination["latitude"],
            destination_longitude=destination["longitude"],
            departure_time=departure_time,
        )

        raw_routes = tomtom_response["routes"]

        # 2. Normalize each provider route and generate its checkpoints.
        route_data: list[
            tuple[str, NormalizedRoute, tuple[RouteCheckpoint, ...]]
        ] = []

        for index, raw_route in enumerate(raw_routes, start=1):
            normalized_route = normalize_tomtom_route(raw_route)

            try:
                checkpoints = generate_route_checkpoints(
                    route=normalized_route,
                    departure_time=departure_time,
                    sampling_interval_miles=sampling_interval_miles,
                )
            except ValueError as exc:
                raise TomTomNormalizationError(
                    "TomTom route data could not be converted "
                    "into valid checkpoints."
                ) from exc

            route_data.append(
                (
                    f"route-{index}",
                    normalized_route,
                    checkpoints,
                )
            )

        # 3. Collect unique checkpoint coordinates across all routes.
        # A coordinate shared by two routes only needs one weather request.
        unique_locations: list[RouteCoordinate] = []
        location_keys: set[tuple[float, float]] = set()

        for _, _, checkpoints in route_data:
            for checkpoint in checkpoints:
                key = (
                    checkpoint.latitude,
                    checkpoint.longitude,
                )

                if key not in location_keys:
                    location_keys.add(key)
                    unique_locations.append(
                        RouteCoordinate(
                            latitude=checkpoint.latitude,
                            longitude=checkpoint.longitude,
                        )
                    )

        # 4. Fetch one shared forecast window for all locations.
        # The client automatically splits large location lists into batches.
        weather_by_location, provider_status = (
            self._fetch_weather(unique_locations, route_data)
        )

        # 5. Match forecasts to checkpoints and analyze route risk.
        analyzed_routes: list[AnalyzedRoute] = []
        recommendation_candidates: list[
            RouteRecommendationCandidate
        ] = []

        for route_id, normalized_route, checkpoints in route_data:
            checkpoint_forecasts = tuple(
                match_checkpoint_forecasts(
                    checkpoint=checkpoint,
                    hourly_weather=weather_by_location.get(
                        (
                            checkpoint.latitude,
                            checkpoint.longitude,
                        ),
                        (),
                    ),
                    load_weight_lbs=load_weight_lbs,
                )
                for checkpoint in checkpoints
            )

            assessments = tuple(
                forecast.arrival_assessment
                for forecast in checkpoint_forecasts
            )

            risk_analysis = analyze_route_risk(
                checkpoints=checkpoints,
                assessments=assessments,
            )

            analyzed_route = AnalyzedRoute(
                route_id=route_id,
                normalized_route=normalized_route,
                checkpoints=checkpoints,
                checkpoint_forecasts=checkpoint_forecasts,
                risk_analysis=risk_analysis,
            )

            analyzed_routes.append(analyzed_route)

            recommendation_candidates.append(
                RouteRecommendationCandidate(
                    route_id=route_id,
                    duration_in_seconds=(
                        normalized_route.travel_time_in_seconds
                    ),
                    risk_analysis=risk_analysis,
                    arrival_assessment=(
                        checkpoint_forecasts[-1].arrival_assessment
                    ),
                )
            )

        # 6. Compare routes using the established recommendation rules.
        recommendation = recommend_route(
            recommendation_candidates
        )

        return RouteAnalysisResult(
            routes=tuple(analyzed_routes),
            recommendation=recommendation,
            weather_provider_status=provider_status,
        )

    def _fetch_weather(
        self,
        locations: list[RouteCoordinate],
        route_data: list[
            tuple[str, NormalizedRoute, tuple[RouteCheckpoint, ...]]
        ],
    ) -> tuple[
        dict[tuple[float, float], tuple[HourlyWeather, ...]],
        WeatherProviderStatus,
    ]:
        """
        Fetch and normalize weather for all unique checkpoint locations.

        A provider request failure makes all locations unavailable.
        Invalid data for one location only affects that location.
        """

        if not locations:
            return {}, WeatherProviderStatus.INVALID_DATA

        all_checkpoints = [
            checkpoint
            for _, _, checkpoints in route_data
            for checkpoint in checkpoints
        ]

        earliest_arrival = min(
            checkpoint.estimated_arrival_time
            for checkpoint in all_checkpoints
        )

        latest_arrival = max(
            checkpoint.estimated_arrival_time
            for checkpoint in all_checkpoints
        )

        forecast_end = latest_arrival + timedelta(hours=48)

        try:
            responses = self._open_meteo_client.fetch_forecasts(
                locations=locations,
                start_time=earliest_arrival,
                end_time=forecast_end,
            )

        except OpenMeteoRequestError:
            return (
                {},
                WeatherProviderStatus.REQUEST_FAILED,
            )

        except OpenMeteoResponseError:
            return (
                {},
                WeatherProviderStatus.RESPONSE_FAILED,
            )

        # The real client checks the response count. Keep this check here
        # as well because injected clients may not provide that guarantee.
        if len(responses) != len(locations):
            return (
                {},
                WeatherProviderStatus.RESPONSE_FAILED,
            )

        weather_by_location: dict[
            tuple[float, float],
            tuple[HourlyWeather, ...],
        ] = {}

        invalid_location_data = False

        for location, response in zip(locations, responses):
            key = (location.latitude, location.longitude)

            try:
                weather_by_location[key] = (
                    normalize_open_meteo_forecast(response)
                )

            except WeatherNormalizationError:
                # Do not let one malformed location discard valid
                # weather data returned for other locations.
                weather_by_location[key] = ()
                invalid_location_data = True

        status = (
            WeatherProviderStatus.INVALID_DATA
            if invalid_location_data
            else WeatherProviderStatus.AVAILABLE
        )

        return weather_by_location, status