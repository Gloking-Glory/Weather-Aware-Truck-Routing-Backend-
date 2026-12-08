from datetime import datetime, timedelta, timezone

import pytest

from route_analysis.domain.forecast import (
    FORECAST_HORIZON_HOURS,
    ForecastStatus,
    match_checkpoint_forecasts,
)
from route_analysis.domain.risk import (
    RiskAssessmentStatus,
    RiskLevel,
)
from route_analysis.domain.route import RouteCheckpoint
from route_analysis.domain.weather import HourlyWeather


ARRIVAL_TIME = datetime(
    2026, 12, 10, 8, 0, tzinfo=timezone.utc
)


def make_checkpoint(arrival_time=ARRIVAL_TIME):
    return RouteCheckpoint(
        checkpoint_index=0,
        distance_in_meters=0,
        latitude=6.5244,
        longitude=3.3792,
        travel_time_in_seconds=0,
        estimated_arrival_time=arrival_time,
    )


def make_weather(sample_time, **overrides):
    values = {
        "sample_time": sample_time,
        "temperature_f": 82.0,
        "wind_speed_mph": 12.0,
        "rain_inches": 0.0,
        "showers_inches": 0.0,
        "snowfall_inches": 0.0,
        "precipitation_probability_percent": 10.0,
        "visibility_meters": 24000.0,
        "weather_code": 1,
    }

    values.update(overrides)

    return HourlyWeather(**values)


def make_hourly_weather(start_time=ARRIVAL_TIME, count=49):
    return tuple(
        make_weather(
            start_time + timedelta(hours=hour)
        )
        for hour in range(count)
    )


def test_matches_forecasts_at_exact_hourly_arrival():
    result = match_checkpoint_forecasts(
        make_checkpoint(),
        make_hourly_weather(),
        load_weight_lbs=35000,
    )

    assert result.status == ForecastStatus.COMPLETE
    assert result.available_forecast_hours == 49
    assert result.missing_forecast_hours == ()

    assert len(result.forecasts) == 49

    assert result.forecasts[0].forecast_hour == 0
    assert result.forecasts[0].estimated_time == ARRIVAL_TIME
    assert result.forecasts[0].sample_time == ARRIVAL_TIME


def test_rounds_fractional_arrival_up_to_containing_hour_boundary():
    arrival_time = ARRIVAL_TIME + timedelta(minutes=25)

    weather = make_hourly_weather(
        start_time=ARRIVAL_TIME + timedelta(hours=1),
    )

    result = match_checkpoint_forecasts(
        make_checkpoint(arrival_time),
        weather,
        load_weight_lbs=35000,
    )

    assert result.status == ForecastStatus.COMPLETE
    assert result.available_forecast_hours == 49

    first_forecast = result.forecasts[0]

    assert first_forecast.estimated_time == arrival_time
    assert first_forecast.sample_time == (
        ARRIVAL_TIME + timedelta(hours=1)
    )


def test_preserves_estimated_time_and_actual_sample_time_separately():
    arrival_time = ARRIVAL_TIME + timedelta(minutes=30)

    result = match_checkpoint_forecasts(
        make_checkpoint(arrival_time),
        make_hourly_weather(),
        load_weight_lbs=35000,
    )

    forecast = result.forecasts[0]

    assert forecast.estimated_time == arrival_time
    assert forecast.sample_time == ARRIVAL_TIME + timedelta(hours=1)


def test_marks_missing_arrival_sample_as_unavailable():
    weather = make_hourly_weather()[1:]

    result = match_checkpoint_forecasts(
        make_checkpoint(),
        weather,
        load_weight_lbs=35000,
    )

    assert result.status == ForecastStatus.PARTIAL
    assert result.available_forecast_hours == 48
    assert result.missing_forecast_hours == (0,)

    assert result.arrival_weather is None
    assert result.arrival_assessment.overall_risk is None
    assert (
        result.arrival_assessment.status
        == RiskAssessmentStatus.UNAVAILABLE
    )


def test_does_not_substitute_later_sample_for_missing_hour():
    weather = list(make_hourly_weather())

    # Remove the 09:00 sample.
    weather.pop(1)

    result = match_checkpoint_forecasts(
        make_checkpoint(),
        weather,
        load_weight_lbs=35000,
    )

    assert 1 in result.missing_forecast_hours

    available_hours = {
        forecast.forecast_hour
        for forecast in result.forecasts
    }

    assert 0 in available_hours
    assert 1 not in available_hours
    assert 2 in available_hours


def test_marks_forecast_partial_when_some_hours_are_missing():
    weather = make_hourly_weather(count=10)

    result = match_checkpoint_forecasts(
        make_checkpoint(),
        weather,
        load_weight_lbs=35000,
    )

    assert result.status == ForecastStatus.PARTIAL
    assert result.available_forecast_hours == 10
    assert result.missing_forecast_hours == tuple(range(10, 49))


def test_marks_forecast_unavailable_when_no_samples_match():
    weather = make_hourly_weather(
        start_time=ARRIVAL_TIME + timedelta(days=5),
        count=5,
    )

    result = match_checkpoint_forecasts(
        make_checkpoint(),
        weather,
        load_weight_lbs=35000,
    )

    assert result.status == ForecastStatus.UNAVAILABLE
    assert result.available_forecast_hours == 0
    assert len(result.missing_forecast_hours) == 49

    assert result.arrival_weather is None
    assert (
        result.arrival_assessment.status
        == RiskAssessmentStatus.UNAVAILABLE
    )


def test_uses_cargo_weight_when_classifying_arrival_wind_risk():
    weather = make_hourly_weather(
        count=1,
    )

    weather = (
        make_weather(
            ARRIVAL_TIME,
            wind_speed_mph=46.0,
        ),
    )

    result = match_checkpoint_forecasts(
        make_checkpoint(),
        weather,
        load_weight_lbs=35000,
    )

    assert (
        result.arrival_assessment.overall_risk
        == RiskLevel.NO_TRAVEL
    )


def test_preserves_partial_risk_assessment_for_available_weather():
    weather = (
        make_weather(
            ARRIVAL_TIME,
            rain_inches=None,
        ),
    )

    result = match_checkpoint_forecasts(
        make_checkpoint(),
        weather,
        load_weight_lbs=35000,
    )

    assert result.arrival_assessment.status == RiskAssessmentStatus.PARTIAL
    assert result.arrival_assessment.overall_risk == RiskLevel.LOW


def test_converts_offset_aware_sample_times_to_utc_for_matching():
    sample_time = datetime(
        2026, 12, 10, 9, 0,
        tzinfo=timezone(timedelta(hours=1)),
    )

    weather = (
        make_weather(sample_time),
    )

    result = match_checkpoint_forecasts(
        make_checkpoint(),
        weather,
        load_weight_lbs=35000,
    )

    assert result.arrival_weather is not None
    assert result.arrival_weather.sample_time == sample_time
    assert result.forecasts[0].forecast_hour == 0


def test_rejects_naive_checkpoint_arrival_time():
    checkpoint = make_checkpoint(
        datetime(2026, 12, 10, 8, 0)
    )

    with pytest.raises(ValueError, match="timezone-aware"):
        match_checkpoint_forecasts(
            checkpoint,
            [],
            load_weight_lbs=35000,
        )


def test_rejects_invalid_weather_items():
    with pytest.raises(ValueError, match="HourlyWeather"):
        match_checkpoint_forecasts(
            make_checkpoint(),
            [object()],
            load_weight_lbs=35000,
        )


def test_rejects_duplicate_weather_sample_times():
    weather = (
        make_weather(ARRIVAL_TIME),
        make_weather(ARRIVAL_TIME),
    )

    with pytest.raises(ValueError, match="unique"):
        match_checkpoint_forecasts(
            make_checkpoint(),
            weather,
            load_weight_lbs=35000,
        )


def test_forecast_horizon_contains_49_positions():
    result = match_checkpoint_forecasts(
        make_checkpoint(),
        make_hourly_weather(),
        load_weight_lbs=35000,
    )

    assert FORECAST_HORIZON_HOURS + 1 == 49
    assert len(result.forecasts) == 49
