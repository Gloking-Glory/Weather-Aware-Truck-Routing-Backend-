from datetime import datetime, timezone

import pytest

from route_analysis.domain.risk import (
    RiskAssessmentStatus,
    RiskClassificationError,
    RiskLevel,
    assess_weather_risk,
    classify_rain_risk,
    classify_snow_risk,
    classify_wind_risk,
)
from route_analysis.domain.weather import HourlyWeather


def make_weather(
    *,
    wind_speed_mph=10.0,
    rain_inches=0.0,
    showers_inches=0.0,
    snowfall_inches=0.0,
):
    return HourlyWeather(
        sample_time=datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc),
        temperature_f=80.0,
        wind_speed_mph=wind_speed_mph,
        rain_inches=rain_inches,
        showers_inches=showers_inches,
        snowfall_inches=snowfall_inches,
        precipitation_probability_percent=10.0,
        visibility_meters=24000.0,
        weather_code=1,
    )


# Wind classification


@pytest.mark.parametrize(
    "wind_speed,expected",
    [
        (0, RiskLevel.LOW),
        (24.99, RiskLevel.LOW),
        (25, RiskLevel.MODERATE),
        (34.99, RiskLevel.MODERATE),
        (35, RiskLevel.HIGH),
        (44.99, RiskLevel.HIGH),
        (45, RiskLevel.SEVERE),
        (54.99, RiskLevel.SEVERE),
        (55, RiskLevel.NO_TRAVEL),
        (70, RiskLevel.NO_TRAVEL),
    ],
)
def test_classifies_wind_risk(wind_speed, expected):
    assert classify_wind_risk(wind_speed, 20_000) == expected


def test_missing_wind_returns_unavailable():
    assert classify_wind_risk(None, 20_000) is None


def test_wind_at_55_mph_is_no_travel_regardless_of_load():
    assert classify_wind_risk(55, 10_000) == RiskLevel.NO_TRAVEL
    assert classify_wind_risk(55, 50_000) == RiskLevel.NO_TRAVEL


def test_wind_from_45_to_below_55_is_no_travel_above_30000_lbs():
    assert classify_wind_risk(45, 30_000) == RiskLevel.SEVERE
    assert classify_wind_risk(45, 30_001) == RiskLevel.NO_TRAVEL
    assert classify_wind_risk(54.99, 30_001) == RiskLevel.NO_TRAVEL


def test_wind_from_35_to_below_45_becomes_severe_above_40000_lbs():
    assert classify_wind_risk(35, 40_000) == RiskLevel.HIGH
    assert classify_wind_risk(35, 40_001) == RiskLevel.SEVERE
    assert classify_wind_risk(44.99, 40_001) == RiskLevel.SEVERE


def test_cargo_adjustments_do_not_affect_wind_below_35_mph():
    assert classify_wind_risk(25, 50_000) == RiskLevel.MODERATE
    assert classify_wind_risk(34.99, 50_000) == RiskLevel.MODERATE


# Rain classification


@pytest.mark.parametrize(
    "rainfall,expected",
    [
        (0, RiskLevel.LOW),
        (0.099, RiskLevel.LOW),
        (0.10, RiskLevel.MODERATE),
        (0.249, RiskLevel.MODERATE),
        (0.25, RiskLevel.HIGH),
        (0.499, RiskLevel.HIGH),
        (0.50, RiskLevel.SEVERE),
        (1.0, RiskLevel.SEVERE),
        (1.001, RiskLevel.NO_TRAVEL),
        (2.0, RiskLevel.NO_TRAVEL),
    ],
)
def test_classifies_rain_risk(rainfall, expected):
    assert classify_rain_risk(rainfall) == expected


def test_missing_rainfall_returns_unavailable():
    assert classify_rain_risk(None) is None


# Snow classification


@pytest.mark.parametrize(
    "snowfall,expected",
    [
        (0, RiskLevel.LOW),
        (0.499, RiskLevel.LOW),
        (0.5, RiskLevel.MODERATE),
        (0.999, RiskLevel.MODERATE),
        (1.0, RiskLevel.HIGH),
        (1.999, RiskLevel.HIGH),
        (2.0, RiskLevel.SEVERE),
        (3.0, RiskLevel.SEVERE),
        (3.001, RiskLevel.NO_TRAVEL),
        (4.0, RiskLevel.NO_TRAVEL),
    ],
)
def test_classifies_snow_risk(snowfall, expected):
    assert classify_snow_risk(snowfall) == expected


def test_missing_snowfall_returns_unavailable():
    assert classify_snow_risk(None) is None


# Combined assessment


def test_assesses_all_weather_factors():
    weather = make_weather(
        wind_speed_mph=30,
        rain_inches=0.2,
        showers_inches=0.05,
        snowfall_inches=1.5,
    )

    result = assess_weather_risk(weather, 20_000)

    assert result.wind_risk == RiskLevel.MODERATE
    assert result.rain_risk == RiskLevel.HIGH
    assert result.snow_risk == RiskLevel.HIGH
    assert result.overall_risk == RiskLevel.HIGH
    assert result.status == RiskAssessmentStatus.COMPLETE


def test_overall_risk_uses_highest_applicable_severity():
    weather = make_weather(
        wind_speed_mph=55,
        rain_inches=0.1,
        showers_inches=0.0,
        snowfall_inches=0.0,
    )

    result = assess_weather_risk(weather, 20_000)

    assert result.wind_risk == RiskLevel.NO_TRAVEL
    assert result.overall_risk == RiskLevel.NO_TRAVEL
    assert result.status == RiskAssessmentStatus.COMPLETE


def test_partial_assessment_preserves_known_risks():
    weather = make_weather(
        wind_speed_mph=40,
        rain_inches=None,
        showers_inches=0.0,
        snowfall_inches=0.0,
    )

    result = assess_weather_risk(weather, 20_000)

    assert result.wind_risk == RiskLevel.HIGH
    assert result.rain_risk is None
    assert result.snow_risk == RiskLevel.LOW
    assert result.overall_risk == RiskLevel.HIGH
    assert result.status == RiskAssessmentStatus.PARTIAL


def test_partial_low_risk_is_not_reported_as_complete():
    weather = make_weather(
        wind_speed_mph=10,
        rain_inches=None,
        showers_inches=0.0,
        snowfall_inches=0.0,
    )

    result = assess_weather_risk(weather, 20_000)

    assert result.overall_risk == RiskLevel.LOW
    assert result.status == RiskAssessmentStatus.PARTIAL


def test_all_missing_weather_factors_are_unavailable():
    weather = make_weather(
        wind_speed_mph=None,
        rain_inches=None,
        showers_inches=0.0,
        snowfall_inches=None,
    )

    result = assess_weather_risk(weather, 20_000)

    assert result.wind_risk is None
    assert result.rain_risk is None
    assert result.snow_risk is None
    assert result.overall_risk is None
    assert result.status == RiskAssessmentStatus.UNAVAILABLE


def test_missing_either_rain_component_makes_rain_risk_unavailable():
    weather = make_weather(
        wind_speed_mph=10,
        rain_inches=0.2,
        showers_inches=None,
        snowfall_inches=0.0,
    )

    result = assess_weather_risk(weather, 20_000)

    assert result.rain_risk is None
    assert result.status == RiskAssessmentStatus.PARTIAL


# Invalid inputs


@pytest.mark.parametrize(
    "value",
    [
        -1,
        float("nan"),
        float("inf"),
        True,
        "35",
    ],
)
def test_rejects_invalid_wind_values(value):
    with pytest.raises(RiskClassificationError):
        classify_wind_risk(value, 20_000)


@pytest.mark.parametrize(
    "value",
    [
        -0.1,
        float("nan"),
        float("inf"),
        True,
        "0.2",
    ],
)
def test_rejects_invalid_rain_values(value):
    with pytest.raises(RiskClassificationError):
        classify_rain_risk(value)


@pytest.mark.parametrize(
    "value",
    [
        -0.1,
        float("nan"),
        float("inf"),
        True,
        "0.5",
    ],
)
def test_rejects_invalid_snow_values(value):
    with pytest.raises(RiskClassificationError):
        classify_snow_risk(value)


@pytest.mark.parametrize(
    "load_weight",
    [
        0,
        -1,
        float("nan"),
        float("inf"),
        True,
        "35000",
    ],
)
def test_rejects_invalid_load_weight(load_weight):
    with pytest.raises(RiskClassificationError):
        classify_wind_risk(30, load_weight)


def test_rejects_invalid_load_weight_during_combined_assessment():
    with pytest.raises(RiskClassificationError):
        assess_weather_risk(make_weather(), 0)


def test_rejects_non_weather_input():
    with pytest.raises(RiskClassificationError):
        assess_weather_risk({}, 20_000)
