from datetime import datetime, timezone

import pytest

from route_analysis.domain.weather import (
    CENTIMETERS_TO_INCHES,
    HourlyWeather,
    WeatherNormalizationError,
    normalize_open_meteo_forecast,
)


def forecast_response():
    return {
        "hourly": {
            "time": [
                "2026-12-10T08:00",
                "2026-12-10T09:00",
            ],
            "temperature_2m": [82.0, 83.0],
            "wind_speed_10m": [12.0, 14.0],
            "rain": [0.1, 0.2],
            "showers": [0.05, 0.0],
            "snowfall": [2.54, 0.0],
            "precipitation_probability": [10, 20],
            "visibility": [24000, 23000],
            "weather_code": [1, 2],
        }
    }


def test_normalizes_hourly_forecast():
    records = normalize_open_meteo_forecast(
        forecast_response()
    )

    assert len(records) == 2
    assert isinstance(records[0], HourlyWeather)

    assert records[0].temperature_f == 82.0
    assert records[0].wind_speed_mph == 12.0
    assert records[0].rain_inches == 0.1
    assert records[0].showers_inches == 0.05
    assert records[0].snowfall_inches == pytest.approx(1.0)
    assert records[0].precipitation_probability_percent == 10
    assert records[0].visibility_meters == 24000
    assert records[0].weather_code == 1


def test_interprets_provider_timestamps_as_utc():
    records = normalize_open_meteo_forecast(
        forecast_response()
    )

    assert records[0].sample_time == datetime(
        2026, 12, 10, 8, 0,
        tzinfo=timezone.utc,
    )


def test_converts_offset_aware_timestamp_to_utc():
    response = forecast_response()
    response["hourly"]["time"] = [
        "2026-12-10T09:00+01:00",
        "2026-12-10T10:00+01:00",
    ]

    records = normalize_open_meteo_forecast(response)

    assert records[0].sample_time == datetime(
        2026, 12, 10, 8, 0,
        tzinfo=timezone.utc,
    )


def test_converts_snowfall_from_centimeters_to_inches():
    records = normalize_open_meteo_forecast(
        forecast_response()
    )

    assert records[0].snowfall_inches == pytest.approx(
        2.54 * CENTIMETERS_TO_INCHES
    )


def test_combines_rain_and_showers():
    records = normalize_open_meteo_forecast(
        forecast_response()
    )

    assert records[0].rainfall_inches == pytest.approx(0.15)
    assert records[1].rainfall_inches == pytest.approx(0.2)


def test_combined_rainfall_is_unavailable_if_rain_is_missing():
    response = forecast_response()
    response["hourly"]["rain"][0] = None

    records = normalize_open_meteo_forecast(response)

    assert records[0].rain_inches is None
    assert records[0].rainfall_inches is None


def test_combined_rainfall_is_unavailable_if_showers_are_missing():
    response = forecast_response()
    response["hourly"]["showers"][0] = None

    records = normalize_open_meteo_forecast(response)

    assert records[0].showers_inches is None
    assert records[0].rainfall_inches is None


def test_preserves_missing_values_as_none():
    response = forecast_response()
    response["hourly"]["wind_speed_10m"][0] = None
    response["hourly"]["temperature_2m"][0] = None
    response["hourly"]["snowfall"][0] = None

    records = normalize_open_meteo_forecast(response)

    assert records[0].wind_speed_mph is None
    assert records[0].temperature_f is None
    assert records[0].snowfall_inches is None


def test_handles_missing_hourly_variables():
    response = {
        "hourly": {
            "time": ["2026-12-10T08:00"],
        }
    }

    records = normalize_open_meteo_forecast(response)

    assert len(records) == 1
    assert records[0].wind_speed_mph is None
    assert records[0].rain_inches is None
    assert records[0].snowfall_inches is None
    assert records[0].weather_code is None


def test_returns_immutable_tuple():
    records = normalize_open_meteo_forecast(
        forecast_response()
    )

    assert isinstance(records, tuple)


@pytest.mark.parametrize(
    "response",
    [
        None,
        [],
        "invalid",
        {},
        {"hourly": None},
        {"hourly": {}},
        {"hourly": {"time": []}},
        {"hourly": {"time": "not-an-array"}},
    ],
)
def test_rejects_invalid_response_structure(response):
    with pytest.raises(WeatherNormalizationError):
        normalize_open_meteo_forecast(response)


@pytest.mark.parametrize(
    "timestamp",
    [
        None,
        123,
        "not-a-timestamp",
    ],
)
def test_rejects_invalid_timestamps(timestamp):
    response = forecast_response()
    response["hourly"]["time"][0] = timestamp

    with pytest.raises(WeatherNormalizationError):
        normalize_open_meteo_forecast(response)


def test_rejects_duplicate_timestamps():
    response = forecast_response()
    response["hourly"]["time"][1] = (
        response["hourly"]["time"][0]
    )

    with pytest.raises(
        WeatherNormalizationError,
        match="strictly increasing",
    ):
        normalize_open_meteo_forecast(response)


def test_rejects_out_of_order_timestamps():
    response = forecast_response()
    response["hourly"]["time"].reverse()

    with pytest.raises(
        WeatherNormalizationError,
        match="strictly increasing",
    ):
        normalize_open_meteo_forecast(response)


@pytest.mark.parametrize(
    "field",
    [
        "temperature_2m",
        "wind_speed_10m",
        "rain",
        "showers",
        "snowfall",
        "precipitation_probability",
        "visibility",
        "weather_code",
    ],
)
def test_rejects_hourly_arrays_with_wrong_length(field):
    response = forecast_response()
    response["hourly"][field] = [1.0]

    with pytest.raises(
        WeatherNormalizationError,
        match="different length",
    ):
        normalize_open_meteo_forecast(response)


def test_rejects_non_array_hourly_variable():
    response = forecast_response()
    response["hourly"]["wind_speed_10m"] = 12.0

    with pytest.raises(WeatherNormalizationError):
        normalize_open_meteo_forecast(response)


@pytest.mark.parametrize(
    "field,value",
    [
        ("wind_speed_10m", -1),
        ("rain", -0.1),
        ("showers", -0.1),
        ("snowfall", -0.1),
        ("precipitation_probability", -1),
        ("precipitation_probability", 101),
        ("visibility", -1),
        ("temperature_2m", float("nan")),
        ("wind_speed_10m", float("inf")),
        ("rain", True),
    ],
)
def test_rejects_invalid_numeric_values(field, value):
    response = forecast_response()
    response["hourly"][field][0] = value

    with pytest.raises(WeatherNormalizationError):
        normalize_open_meteo_forecast(response)


def test_preserves_missing_weather_code():
    response = forecast_response()
    response["hourly"]["weather_code"][0] = None

    records = normalize_open_meteo_forecast(response)

    assert records[0].weather_code is None


@pytest.mark.parametrize(
    "value",
    [
        1.0,
        -1,
        100,
        True,
    ],
)
def test_rejects_invalid_weather_codes(value):
    response = forecast_response()
    response["hourly"]["weather_code"][0] = value

    with pytest.raises(WeatherNormalizationError):
        normalize_open_meteo_forecast(response)
