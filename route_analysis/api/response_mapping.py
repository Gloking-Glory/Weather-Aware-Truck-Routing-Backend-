from route_analysis.domain.risk import WeatherRiskAssessment
from route_analysis.domain.route import NormalizedRoute, RouteCheckpoint
from route_analysis.domain.route_geometry import (
    METERS_PER_MILE,
    extract_route_segment_coordinates,
)
from route_analysis.domain.route_recommendation import (
    RouteRecommendation,
)
from route_analysis.domain.forecast import (
    CheckpointForecast,
    HourlyForecastAssessment,
)
from route_analysis.domain.route_risk import (
    RouteRiskAnalysis,
    RouteRiskSegment,
)
from route_analysis.domain.weather import HourlyWeather
from route_analysis.services.analysis import (
    AnalyzedRoute,
    RouteAnalysisResult,
)


def _serialize_weather(weather: HourlyWeather | None) -> dict | None:
    """Convert one weather sample into API-friendly data."""

    if weather is None:
        return None

    return {
        "sample_time": weather.sample_time.isoformat(),
        "temperature_f": weather.temperature_f,
        "wind_speed_mph": weather.wind_speed_mph,
        "rain_inches": weather.rain_inches,
        "showers_inches": weather.showers_inches,
        "rainfall_inches": weather.rainfall_inches,
        "snowfall_inches": weather.snowfall_inches,
        "precipitation_probability_percent": (
            weather.precipitation_probability_percent
        ),
        "visibility_meters": weather.visibility_meters,
        "weather_code": weather.weather_code,
    }


def _serialize_risk_assessment(
    assessment: WeatherRiskAssessment,
) -> dict:
    """Convert weather-factor risk classifications into API data."""

    return {
        "wind_risk": (
            assessment.wind_risk.value
            if assessment.wind_risk is not None
            else None
        ),
        "rain_risk": (
            assessment.rain_risk.value
            if assessment.rain_risk is not None
            else None
        ),
        "snow_risk": (
            assessment.snow_risk.value
            if assessment.snow_risk is not None
            else None
        ),
        "overall_risk": (
            assessment.overall_risk.value
            if assessment.overall_risk is not None
            else None
        ),
        "assessment_status": assessment.status.value,
    }


def _serialize_checkpoint_forecast(
    forecast: HourlyForecastAssessment,
) -> dict:
    """Serialize one available hourly checkpoint forecast."""

    return {
        "forecast_hour": forecast.forecast_hour,
        "estimated_time": forecast.estimated_time.isoformat(),
        "sample_time": forecast.sample_time.isoformat(),
        "weather": _serialize_weather(forecast.weather),
        "risk": _serialize_risk_assessment(
            forecast.risk_assessment
        ),
    }


def _serialize_checkpoint(
    checkpoint: RouteCheckpoint,
    forecast: CheckpointForecast,
) -> dict:
    """Combine checkpoint geometry, arrival weather and forecasts."""

    arrival_weather = forecast.arrival_weather
    arrival_assessment = forecast.arrival_assessment

    return {
        "checkpoint_index": checkpoint.checkpoint_index,
        "distance_miles": (
            checkpoint.distance_in_meters / METERS_PER_MILE
        ),
        "latitude": checkpoint.latitude,
        "longitude": checkpoint.longitude,
        "estimated_arrival_time": (
            checkpoint.estimated_arrival_time.isoformat()
        ),
        "forecast_status": forecast.status.value,
        "available_forecast_hours": (
            forecast.available_forecast_hours
        ),
        "missing_forecast_hours": list(
            forecast.missing_forecast_hours
        ),
        "weather_sample_time": (
            arrival_weather.sample_time.isoformat()
            if arrival_weather is not None
            else None
        ),
        "risk_level": (
            arrival_assessment.overall_risk.value
            if arrival_assessment.overall_risk is not None
            else None
        ),
        "risk_assessment_status": arrival_assessment.status.value,
        "weather": _serialize_weather(arrival_weather),
        "forecasts": [
            _serialize_checkpoint_forecast(item)
            for item in forecast.forecasts
        ],
    }


def _serialize_risk_segment(
    segment: RouteRiskSegment,
    checkpoint_forecasts: tuple[CheckpointForecast, ...],
    normalized_route: NormalizedRoute,
    route_id: str,
    segment_index: int,
) -> dict:
    """Serialize one route segment, its geometry and hourly risk forecast."""

    start_forecast = checkpoint_forecasts[
        segment.start_checkpoint_index
    ]

    start_distance_in_meters = (
        segment.start_distance_miles * METERS_PER_MILE
    )
    end_distance_in_meters = (
        segment.end_distance_miles * METERS_PER_MILE
    )

    return {
        "id": f"{route_id}-segment-{segment_index}",
        "start_checkpoint_index": segment.start_checkpoint_index,
        "end_checkpoint_index": segment.end_checkpoint_index,
        "start_distance_miles": segment.start_distance_miles,
        "end_distance_miles": segment.end_distance_miles,
        "distance_miles": segment.distance_miles,
        "geometry": {
            "type": "LineString",
            "coordinates": extract_route_segment_coordinates(
                normalized_route,
                start_distance_in_meters,
                end_distance_in_meters,
            ),
        },
        "risk_level": (
            segment.risk_level.value
            if segment.risk_level is not None
            else None
        ),
        "assessment_status": segment.assessment_status.value,
        "forecasts": _serialize_risk_segment_forecasts(
            start_forecast
        ),
    }


def _serialize_risk_segment_forecasts(
    checkpoint_forecast: CheckpointForecast,
) -> list[dict]:
    """
    Return hourly risk levels for the segment's starting checkpoint.

    Segment weather risk is based on the forecast at its upstream
    checkpoint, so its hourly risk series comes from that checkpoint.
    """

    return [
        {
            "forecast_hour": item.forecast_hour,
            "estimated_time": item.estimated_time.isoformat(),
            "sample_time": item.sample_time.isoformat(),
            "risk_level": (
                item.risk_assessment.overall_risk.value
                if item.risk_assessment.overall_risk is not None
                else None
            ),
            "assessment_status": item.risk_assessment.status.value,
        }
        for item in checkpoint_forecast.forecasts
    ]


def _serialize_risk_summary(
    analysis: RouteRiskAnalysis,
) -> dict:
    """Serialize classified mileage and assessment coverage."""

    summary = analysis.summary

    return {
        "low_miles": summary.low_miles,
        "moderate_miles": summary.moderate_miles,
        "high_miles": summary.high_miles,
        "severe_miles": summary.severe_miles,
        "no_travel_miles": summary.no_travel_miles,
        "partially_assessed_miles": (
            summary.partially_assessed_miles
        ),
        "unavailable_miles": summary.unavailable_miles,
        "average_risk_score": summary.average_risk_score,
        "assessment_status": summary.assessment_status.value,
    }


def _serialize_route(
    route: AnalyzedRoute,
    route_number: int,
) -> dict:
    """Convert one analyzed route into its API representation."""

    normalized_route: NormalizedRoute = route.normalized_route

    return {
        "id": route.route_id,
        "name": f"Route {route_number}",
        "distance_miles": (
            normalized_route.distance_in_meters / METERS_PER_MILE
        ),
        "duration_minutes": (
            normalized_route.travel_time_in_seconds / 60
        ),
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [coordinate.longitude, coordinate.latitude]
                for coordinate in normalized_route.coordinates
            ],
        },
        "risk_summary_miles": _serialize_risk_summary(
            route.risk_analysis
        ),
        "risk_segments": [
            _serialize_risk_segment(
                segment=segment,
                checkpoint_forecasts=route.checkpoint_forecasts,
                normalized_route=normalized_route,
                route_id=route.route_id,
                segment_index=index,
            )
            for index, segment in enumerate(
                route.risk_analysis.segments
            )
        ],
        "checkpoints": [
            _serialize_checkpoint(checkpoint, forecast)
            for checkpoint, forecast in zip(
                route.checkpoints,
                route.checkpoint_forecasts,
                strict=True,
            )
        ],
    }


def serialize_route_analysis_result(
    result: RouteAnalysisResult,
) -> dict:
    """
    Convert the complete domain result into the public API response.

    This module deliberately contains no HTTP or provider logic.
    """

    recommendation: RouteRecommendation = result.recommendation

    return {
        "analysis_status": recommendation.status.value,
        "recommended_route_id": (
            recommendation.recommended_route_id
        ),
        "weather_provider_status": (
            result.weather_provider_status.value
        ),
        "routes": [
            _serialize_route(route, index)
            for index, route in enumerate(result.routes, start=1)
        ],
    }
