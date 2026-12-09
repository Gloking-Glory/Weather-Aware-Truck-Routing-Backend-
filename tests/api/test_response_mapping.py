from datetime import datetime, timedelta, timezone

from route_analysis.api.response_mapping import (
    serialize_route_analysis_result,
)
from route_analysis.domain.forecast import (
    CheckpointForecast,
    ForecastStatus,
    HourlyForecastAssessment,
)
from route_analysis.domain.risk import (
    RiskAssessmentStatus,
    RiskLevel,
    WeatherRiskAssessment,
)
from route_analysis.domain.route import (
    NormalizedRoute,
    RouteCheckpoint,
    RouteCoordinate,
    RouteProgressPoint,
)
from route_analysis.domain.route_recommendation import (
    RecommendationStatus,
    RouteRecommendation,
)
from route_analysis.domain.route_risk import (
    RouteRiskAnalysis,
    RouteRiskSegment,
    RouteRiskSummary,
)
from route_analysis.domain.weather import HourlyWeather
from route_analysis.services.analysis import (
    AnalyzedRoute,
    RouteAnalysisResult,
    WeatherProviderStatus,
)


ARRIVAL_TIME = datetime(
    2026, 12, 10, 8, 0, tzinfo=timezone.utc
)


def make_weather(sample_time: datetime) -> HourlyWeather:
    return HourlyWeather(
        sample_time=sample_time,
        temperature_f=82.0,
        wind_speed_mph=20.0,
        rain_inches=0.05,
        showers_inches=0.02,
        snowfall_inches=0.0,
        precipitation_probability_percent=10.0,
        visibility_meters=10_000.0,
        weather_code=1,
    )


def make_assessment() -> WeatherRiskAssessment:
    return WeatherRiskAssessment(
        wind_risk=RiskLevel.LOW,
        rain_risk=RiskLevel.LOW,
        snow_risk=RiskLevel.LOW,
        overall_risk=RiskLevel.LOW,
        status=RiskAssessmentStatus.COMPLETE,
    )


def make_checkpoint_forecast(
    arrival_time: datetime,
) -> CheckpointForecast:
    weather = make_weather(arrival_time)
    assessment = make_assessment()

    hourly_forecast = HourlyForecastAssessment(
        forecast_hour=0,
        estimated_time=arrival_time,
        sample_time=weather.sample_time,
        weather=weather,
        risk_assessment=assessment,
    )

    return CheckpointForecast(
        status=ForecastStatus.PARTIAL,
        available_forecast_hours=1,
        missing_forecast_hours=tuple(range(1, 49)),
        forecasts=(hourly_forecast,),
        arrival_weather=weather,
        arrival_assessment=assessment,
    )


def make_unavailable_checkpoint_forecast() -> CheckpointForecast:
    unavailable_assessment = WeatherRiskAssessment(
        wind_risk=None,
        rain_risk=None,
        snow_risk=None,
        overall_risk=None,
        status=RiskAssessmentStatus.UNAVAILABLE,
    )

    return CheckpointForecast(
        status=ForecastStatus.UNAVAILABLE,
        available_forecast_hours=0,
        missing_forecast_hours=tuple(range(49)),
        forecasts=(),
        arrival_weather=None,
        arrival_assessment=unavailable_assessment,
    )


def make_result() -> RouteAnalysisResult:
    origin = RouteCoordinate(
        latitude=6.5244,
        longitude=3.3792,
    )
    destination = RouteCoordinate(
        latitude=7.3775,
        longitude=3.947,
    )

    normalized_route = NormalizedRoute(
        distance_in_meters=1_609.344,
        travel_time_in_seconds=3_600,
        coordinates=(origin, destination),
        progress=(
            RouteProgressPoint(0, 0, 0),
            RouteProgressPoint(1, 1_609.344, 3_600),
        ),
        sections=(),
    )

    checkpoints = (
        RouteCheckpoint(
            checkpoint_index=0,
            distance_in_meters=0,
            latitude=origin.latitude,
            longitude=origin.longitude,
            travel_time_in_seconds=0,
            estimated_arrival_time=ARRIVAL_TIME,
        ),
        RouteCheckpoint(
            checkpoint_index=1,
            distance_in_meters=1_609.344,
            latitude=destination.latitude,
            longitude=destination.longitude,
            travel_time_in_seconds=3_600,
            estimated_arrival_time=ARRIVAL_TIME + timedelta(hours=1),
        ),
    )

    checkpoint_forecasts = (
        make_checkpoint_forecast(ARRIVAL_TIME),
        make_checkpoint_forecast(
            ARRIVAL_TIME + timedelta(hours=1)
        ),
    )

    risk_segment = RouteRiskSegment(
        start_checkpoint_index=0,
        end_checkpoint_index=1,
        start_distance_miles=0,
        end_distance_miles=1,
        distance_miles=1,
        risk_level=RiskLevel.LOW,
        assessment_status=RiskAssessmentStatus.COMPLETE,
    )

    risk_summary = RouteRiskSummary(
        low_miles=1,
        moderate_miles=0,
        high_miles=0,
        severe_miles=0,
        no_travel_miles=0,
        partially_assessed_miles=0,
        unavailable_miles=0,
        average_risk_score=0,
        assessment_status=RiskAssessmentStatus.COMPLETE,
    )

    analyzed_route = AnalyzedRoute(
        route_id="route-1",
        normalized_route=normalized_route,
        checkpoints=checkpoints,
        checkpoint_forecasts=checkpoint_forecasts,
        risk_analysis=RouteRiskAnalysis(
            segments=(risk_segment,),
            summary=risk_summary,
        ),
    )

    return RouteAnalysisResult(
        routes=(analyzed_route,),
        recommendation=RouteRecommendation(
            status=RecommendationStatus.RECOMMENDED,
            recommended_route_id="route-1",
        ),
        weather_provider_status=WeatherProviderStatus.AVAILABLE,
    )


def test_serialize_route_analysis_result_returns_api_contract():
    result = serialize_route_analysis_result(make_result())

    assert result["analysis_status"] == "RECOMMENDED"
    assert result["recommended_route_id"] == "route-1"
    assert result["weather_provider_status"] == "AVAILABLE"
    assert len(result["routes"]) == 1

    route = result["routes"][0]

    assert route["id"] == "route-1"
    assert route["name"] == "Route 1"
    assert route["distance_miles"] == 1
    assert route["duration_minutes"] == 60

    assert route["geometry"] == {
        "type": "LineString",
        "coordinates": [
            [3.3792, 6.5244],
            [3.947, 7.3775],
        ],
    }

    assert route["risk_summary_miles"]["low_miles"] == 1
    assert route["risk_summary_miles"]["average_risk_score"] == 0

    segment = route["risk_segments"][0]

    assert segment["id"] == "route-1-segment-0"
    assert segment["start_checkpoint_index"] == 0
    assert segment["end_checkpoint_index"] == 1
    assert segment["geometry"] == {
        "type": "LineString",
        "coordinates": [
            [3.3792, 6.5244],
            [3.947, 7.3775],
        ],
    }

    assert segment["risk_level"] == "LOW"
    assert segment["assessment_status"] == "COMPLETE"
    
    forecast = segment["forecasts"][0]

    assert forecast["forecast_hour"] == 0
    assert forecast["estimated_time"] == (
        "2026-12-10T08:00:00+00:00"
    )
    assert forecast["sample_time"] == (
        "2026-12-10T08:00:00+00:00"
    )
    assert forecast["risk_level"] == "LOW"
    assert forecast["assessment_status"] == "COMPLETE"

    checkpoint = route["checkpoints"][0]

    assert checkpoint["forecast_status"] == "PARTIAL"
    assert checkpoint["available_forecast_hours"] == 1
    assert checkpoint["missing_forecast_hours"] == list(range(1, 49))
    assert checkpoint["risk_level"] == "LOW"
    assert checkpoint["weather"]["rainfall_inches"] == 0.07
    assert checkpoint["forecasts"][0]["risk"]["overall_risk"] == "LOW"


def test_serialize_unavailable_checkpoint_keeps_missing_weather_null():
    forecast = make_unavailable_checkpoint_forecast()

    result = make_result()
    route = result.routes[0]

    modified_route = AnalyzedRoute(
        route_id=route.route_id,
        normalized_route=route.normalized_route,
        checkpoints=route.checkpoints,
        checkpoint_forecasts=(
            forecast,
            route.checkpoint_forecasts[1],
        ),
        risk_analysis=route.risk_analysis,
    )

    modified_result = RouteAnalysisResult(
        routes=(modified_route,),
        recommendation=RouteRecommendation(
            status=RecommendationStatus.INSUFFICIENT_DATA,
            recommended_route_id=None,
        ),
        weather_provider_status=WeatherProviderStatus.REQUEST_FAILED,
    )

    response = serialize_route_analysis_result(modified_result)

    assert response["analysis_status"] == "INSUFFICIENT_DATA"
    assert response["recommended_route_id"] is None
    assert response["weather_provider_status"] == "REQUEST_FAILED"

    checkpoint = response["routes"][0]["checkpoints"][0]

    assert checkpoint["forecast_status"] == "UNAVAILABLE"
    assert checkpoint["available_forecast_hours"] == 0
    assert checkpoint["weather_sample_time"] is None
    assert checkpoint["risk_level"] is None
    assert checkpoint["weather"] is None
    assert checkpoint["forecasts"] == []
    assert checkpoint["risk_assessment_status"] == "UNAVAILABLE"
