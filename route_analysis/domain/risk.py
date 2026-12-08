from dataclasses import dataclass
from enum import Enum
import math

from route_analysis.domain.weather import HourlyWeather


class RiskClassificationError(ValueError):
    """Raised when weather or cargo data cannot be classified."""


class RiskLevel(str, Enum):
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    SEVERE = "SEVERE"
    NO_TRAVEL = "NO_TRAVEL"

    @property
    def severity(self) -> int:
        """Return the numeric ordering of this risk level."""

        return {
            RiskLevel.LOW: 0,
            RiskLevel.MODERATE: 1,
            RiskLevel.HIGH: 2,
            RiskLevel.SEVERE: 3,
            RiskLevel.NO_TRAVEL: 4,
        }[self]


class RiskAssessmentStatus(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True)
class WeatherRiskAssessment:
    """Risk classifications for one hourly weather sample."""

    wind_risk: RiskLevel | None
    rain_risk: RiskLevel | None
    snow_risk: RiskLevel | None
    overall_risk: RiskLevel | None
    status: RiskAssessmentStatus


def _validate_optional_non_negative_number(
    value: float | None,
    field_name: str,
) -> float | None:
    """Validate an optional non-negative finite numeric value."""

    if value is None:
        return None

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):
        raise RiskClassificationError(
            f"{field_name} must be a non-negative finite number or None."
        )

    return float(value)


def _validate_load_weight(load_weight_lbs: float) -> float:
    """Validate the cargo weight used for wind-risk adjustments."""

    if (
        isinstance(load_weight_lbs, bool)
        or not isinstance(load_weight_lbs, (int, float))
        or not math.isfinite(load_weight_lbs)
        or load_weight_lbs <= 0
    ):
        raise RiskClassificationError(
            "Load weight must be a positive finite number."
        )

    return float(load_weight_lbs)


def classify_wind_risk(
    wind_speed_mph: float | None,
    load_weight_lbs: float,
) -> RiskLevel | None:
    """Classify wind risk, including cargo-weight adjustments."""

    wind_speed = _validate_optional_non_negative_number(
        wind_speed_mph,
        "Wind speed",
    )
    load_weight = _validate_load_weight(load_weight_lbs)

    if wind_speed is None:
        return None

    if wind_speed >= 55:
        return RiskLevel.NO_TRAVEL

    if wind_speed >= 45:
        if load_weight > 30_000:
            return RiskLevel.NO_TRAVEL
        return RiskLevel.SEVERE

    if wind_speed >= 35:
        if load_weight > 40_000:
            return RiskLevel.SEVERE
        return RiskLevel.HIGH

    if wind_speed >= 25:
        return RiskLevel.MODERATE

    return RiskLevel.LOW


def classify_rain_risk(
    rainfall_inches: float | None,
) -> RiskLevel | None:
    """Classify combined hourly rain and shower accumulation."""

    rainfall = _validate_optional_non_negative_number(
        rainfall_inches,
        "Rainfall",
    )

    if rainfall is None:
        return None

    if rainfall > 1.0:
        return RiskLevel.NO_TRAVEL

    if rainfall >= 0.5:
        return RiskLevel.SEVERE

    if rainfall >= 0.25:
        return RiskLevel.HIGH

    if rainfall >= 0.10:
        return RiskLevel.MODERATE

    return RiskLevel.LOW


def classify_snow_risk(
    snowfall_inches: float | None,
) -> RiskLevel | None:
    """Classify hourly snowfall accumulation."""

    snowfall = _validate_optional_non_negative_number(
        snowfall_inches,
        "Snowfall",
    )

    if snowfall is None:
        return None

    if snowfall > 3.0:
        return RiskLevel.NO_TRAVEL

    if snowfall >= 2.0:
        return RiskLevel.SEVERE

    if snowfall >= 1.0:
        return RiskLevel.HIGH

    if snowfall >= 0.5:
        return RiskLevel.MODERATE

    return RiskLevel.LOW


def assess_weather_risk(
    weather: HourlyWeather,
    load_weight_lbs: float,
) -> WeatherRiskAssessment:
    """
    Assess wind, rain and snow risk for one hourly weather sample.

    overall_risk is the highest known factor risk. Check status before
    treating the result as a complete assessment: a partial assessment
    cannot establish that the weather is safe.
    """

    if not isinstance(weather, HourlyWeather):
        raise RiskClassificationError(
            "Weather must be an HourlyWeather instance."
        )

    load_weight = _validate_load_weight(load_weight_lbs)

    wind_risk = classify_wind_risk(
        weather.wind_speed_mph,
        load_weight,
    )
    rain_risk = classify_rain_risk(weather.rainfall_inches)
    snow_risk = classify_snow_risk(weather.snowfall_inches)

    available_risks = [
        risk
        for risk in (wind_risk, rain_risk, snow_risk)
        if risk is not None
    ]

    if not available_risks:
        status = RiskAssessmentStatus.UNAVAILABLE
        overall_risk = None
    else:
        overall_risk = max(
            available_risks,
            key=lambda risk: risk.severity,
        )

        status = (
            RiskAssessmentStatus.COMPLETE
            if len(available_risks) == 3
            else RiskAssessmentStatus.PARTIAL
        )

    return WeatherRiskAssessment(
        wind_risk=wind_risk,
        rain_risk=rain_risk,
        snow_risk=snow_risk,
        overall_risk=overall_risk,
        status=status,
    )
