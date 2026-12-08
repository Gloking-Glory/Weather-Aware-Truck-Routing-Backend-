from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Sequence

from route_analysis.domain.risk import (
    RiskAssessmentStatus,
    WeatherRiskAssessment,
    assess_weather_risk,
)
from route_analysis.domain.route import RouteCheckpoint
from route_analysis.domain.weather import HourlyWeather


FORECAST_HORIZON_HOURS = 48


class ForecastStatus(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True)
class HourlyForecastAssessment:
    """Weather and risk information for one forecast offset."""

    forecast_hour: int
    estimated_time: datetime
    sample_time: datetime
    weather: HourlyWeather
    risk_assessment: WeatherRiskAssessment


@dataclass(frozen=True)
class CheckpointForecast:
    """Matched forecast data and risk assessment for one checkpoint."""

    status: ForecastStatus
    available_forecast_hours: int
    missing_forecast_hours: tuple[int, ...]
    forecasts: tuple[HourlyForecastAssessment, ...]
    arrival_weather: HourlyWeather | None
    arrival_assessment: WeatherRiskAssessment


def _ceil_to_hour(value: datetime) -> datetime:
    """
    Round a timezone-aware datetime up to the next UTC hour.

    An exact hourly boundary remains unchanged.
    """

    utc_value = value.astimezone(timezone.utc)

    rounded = utc_value.replace(
        minute=0,
        second=0,
        microsecond=0,
    )

    if rounded < utc_value:
        rounded += timedelta(hours=1)

    return rounded


def _unavailable_assessment() -> WeatherRiskAssessment:
    """Represent missing arrival weather without assuming low risk."""

    return WeatherRiskAssessment(
        wind_risk=None,
        rain_risk=None,
        snow_risk=None,
        overall_risk=None,
        status=RiskAssessmentStatus.UNAVAILABLE,
    )


def match_checkpoint_forecasts(
    checkpoint: RouteCheckpoint,
    hourly_weather: Sequence[HourlyWeather],
    load_weight_lbs: float,
) -> CheckpointForecast:
    """
    Match hourly weather to a checkpoint's arrival time and next 48 hours.

    For each forecast offset, the expected provider sample is the UTC hour
    containing the estimated time, represented by its ending hour boundary.

    Missing samples remain missing. A later sample is never substituted.
    """

    if not isinstance(checkpoint, RouteCheckpoint):
        raise ValueError(
            "Checkpoint must be a RouteCheckpoint instance."
        )

    arrival_time = checkpoint.estimated_arrival_time

    if (
        not isinstance(arrival_time, datetime)
        or arrival_time.tzinfo is None
        or arrival_time.utcoffset() is None
    ):
        raise ValueError(
            "Checkpoint arrival time must be timezone-aware."
        )

    if not isinstance(hourly_weather, (list, tuple)):
        raise ValueError(
            "Hourly weather must be a list or tuple."
        )

    weather_by_time = {}

    for weather in hourly_weather:
        if not isinstance(weather, HourlyWeather):
            raise ValueError(
                "Every weather sample must be an HourlyWeather instance."
            )

        sample_time = weather.sample_time

        if (
            not isinstance(sample_time, datetime)
            or sample_time.tzinfo is None
            or sample_time.utcoffset() is None
        ):
            raise ValueError(
                "Weather sample times must be timezone-aware."
            )

        normalized_time = sample_time.astimezone(timezone.utc)

        if normalized_time in weather_by_time:
            raise ValueError(
                "Weather sample timestamps must be unique."
            )

        weather_by_time[normalized_time] = weather

    forecasts = []
    missing_hours = []

    for forecast_hour in range(FORECAST_HORIZON_HOURS + 1):
        estimated_time = (
            arrival_time + timedelta(hours=forecast_hour)
        )

        expected_sample_time = _ceil_to_hour(estimated_time)

        weather = weather_by_time.get(expected_sample_time)

        if weather is None:
            missing_hours.append(forecast_hour)
            continue

        assessment = assess_weather_risk(
            weather,
            load_weight_lbs,
        )

        forecasts.append(
            HourlyForecastAssessment(
                forecast_hour=forecast_hour,
                estimated_time=estimated_time,
                sample_time=weather.sample_time,
                weather=weather,
                risk_assessment=assessment,
            )
        )

    available_count = len(forecasts)

    if available_count == FORECAST_HORIZON_HOURS + 1:
        status = ForecastStatus.COMPLETE
    elif available_count > 0:
        status = ForecastStatus.PARTIAL
    else:
        status = ForecastStatus.UNAVAILABLE

    arrival_forecast = next(
        (
            forecast
            for forecast in forecasts
            if forecast.forecast_hour == 0
        ),
        None,
    )

    return CheckpointForecast(
        status=status,
        available_forecast_hours=available_count,
        missing_forecast_hours=tuple(missing_hours),
        forecasts=tuple(forecasts),
        arrival_weather=(
            arrival_forecast.weather
            if arrival_forecast is not None
            else None
        ),
        arrival_assessment=(
            arrival_forecast.risk_assessment
            if arrival_forecast is not None
            else _unavailable_assessment()
        ),
    )
