from datetime import datetime, timedelta, timezone

import httpx
import pytest
import respx

from route_analysis.clients.open_meteo import (
    MAX_LOCATIONS_PER_REQUEST,
    OPEN_METEO_BASE_URL,
    OPEN_METEO_FORECAST_ENDPOINT,
    OpenMeteoClient,
    OpenMeteoConfigurationError,
    OpenMeteoRequestError,
    OpenMeteoResponseError,
)
from route_analysis.domain.route import RouteCoordinate


FORECAST_URL = (
    f"{OPEN_METEO_BASE_URL}{OPEN_METEO_FORECAST_ENDPOINT}"
)

START_TIME = datetime(
    2026, 12, 10, 8, 0, tzinfo=timezone.utc
)

END_TIME = datetime(
    2026, 12, 12, 8, 0, tzinfo=timezone.utc
)

LAGOS = RouteCoordinate(
    latitude=6.5244,
    longitude=3.3792,
)

IBADAN = RouteCoordinate(
    latitude=7.3775,
    longitude=3.9470,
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
            "rain": [0.0, 0.1],
            "showers": [0.0, 0.0],
            "snowfall": [0.0, 0.0],
            "precipitation_probability": [10, 20],
            "visibility": [24000, 23000],
            "weather_code": [1, 2],
        }
    }


def test_fetches_forecast_for_one_location():
    with respx.mock:
        route = respx.get(FORECAST_URL).mock(
            return_value=httpx.Response(
                200,
                json=forecast_response(),
            )
        )

        with OpenMeteoClient() as client:
            result = client.fetch_forecasts(
                [LAGOS],
                START_TIME,
                END_TIME,
            )

    assert len(result) == 1
    assert result[0]["hourly"]["temperature_2m"] == [82.0, 83.0]

    request = route.calls.last.request

    assert request.url.params["latitude"] == str(LAGOS.latitude)
    assert request.url.params["longitude"] == str(LAGOS.longitude)
    assert request.url.params["temperature_unit"] == "fahrenheit"
    assert request.url.params["wind_speed_unit"] == "mph"
    assert request.url.params["precipitation_unit"] == "inch"
    assert request.url.params["timezone"] == "GMT"


def test_fetches_forecasts_for_multiple_locations():
    with respx.mock:
        route = respx.get(FORECAST_URL).mock(
            return_value=httpx.Response(
                200,
                json=[
                    forecast_response(),
                    forecast_response(),
                ],
            )
        )

        with OpenMeteoClient() as client:
            result = client.fetch_forecasts(
                [LAGOS, IBADAN],
                START_TIME,
                END_TIME,
            )

    assert len(result) == 2
    assert route.called

    request = route.calls.last.request

    assert request.url.params["latitude"] == (
        f"{LAGOS.latitude},{IBADAN.latitude}"
    )

    assert request.url.params["longitude"] == (
        f"{LAGOS.longitude},{IBADAN.longitude}"
    )


def test_formats_requested_time_range_as_utc_hour_boundaries():
    start = datetime(
        2026, 12, 10, 8, 30,
        tzinfo=timezone(timedelta(hours=1)),
    )

    end = datetime(
        2026, 12, 11, 8, 30,
        tzinfo=timezone(timedelta(hours=1)),
    )

    with respx.mock:
        route = respx.get(FORECAST_URL).mock(
            return_value=httpx.Response(
                200,
                json=forecast_response(),
            )
        )

        with OpenMeteoClient() as client:
            client.fetch_forecasts([LAGOS], start, end)

    params = route.calls.last.request.url.params

    assert params["start_hour"] == "2026-12-10T07:00"
    assert params["end_hour"] == "2026-12-11T08:00"


def test_splits_large_location_lists_into_batches():
    locations = [
        RouteCoordinate(
            latitude=6.0 + index * 0.01,
            longitude=3.0 + index * 0.01,
        )
        for index in range(MAX_LOCATIONS_PER_REQUEST + 1)
    ]

    def response_for_request(request):
        batch_size = len(
            request.url.params["latitude"].split(",")
        )

        payload = forecast_response()

        if batch_size == 1:
            return httpx.Response(200, json=payload)

        return httpx.Response(
            200,
            json=[payload for _ in range(batch_size)],
        )

    with respx.mock:
        route = respx.get(FORECAST_URL).mock(
            side_effect=response_for_request
        )

        with OpenMeteoClient() as client:
            result = client.fetch_forecasts(
                locations,
                START_TIME,
                END_TIME,
            )

    assert len(result) == MAX_LOCATIONS_PER_REQUEST + 1
    assert route.call_count == 2

    first_request = route.calls[0].request
    second_request = route.calls[1].request

    assert len(
        first_request.url.params["latitude"].split(",")
    ) == MAX_LOCATIONS_PER_REQUEST

    assert len(
        second_request.url.params["latitude"].split(",")
    ) == 1


def test_rejects_empty_location_list():
    with OpenMeteoClient() as client:
        with pytest.raises(OpenMeteoRequestError):
            client.fetch_forecasts(
                [],
                START_TIME,
                END_TIME,
            )


@pytest.mark.parametrize(
    "location",
    [
        RouteCoordinate(float("nan"), 3.0),
        RouteCoordinate(6.0, float("inf")),
        RouteCoordinate(91.0, 3.0),
        RouteCoordinate(6.0, 181.0),
        RouteCoordinate(True, 3.0),
    ],
)
def test_rejects_invalid_coordinates(location):
    with OpenMeteoClient() as client:
        with pytest.raises(OpenMeteoRequestError):
            client.fetch_forecasts(
                [location],
                START_TIME,
                END_TIME,
            )


def test_rejects_naive_datetime():
    naive_time = datetime(2026, 12, 10, 8, 0)

    with OpenMeteoClient() as client:
        with pytest.raises(
            OpenMeteoRequestError,
            match="timezone-aware",
        ):
            client.fetch_forecasts(
                [LAGOS],
                naive_time,
                END_TIME,
            )


def test_rejects_end_time_before_start_time():
    with OpenMeteoClient() as client:
        with pytest.raises(
            OpenMeteoRequestError,
            match="before start time",
        ):
            client.fetch_forecasts(
                [LAGOS],
                END_TIME,
                START_TIME,
            )


def test_rejects_invalid_http_status():
    with respx.mock:
        respx.get(FORECAST_URL).mock(
            return_value=httpx.Response(503)
        )

        with OpenMeteoClient() as client:
            with pytest.raises(
                OpenMeteoRequestError,
                match="HTTP 503",
            ):
                client.fetch_forecasts(
                    [LAGOS],
                    START_TIME,
                    END_TIME,
                )


def test_translates_request_timeout():
    with respx.mock:
        respx.get(FORECAST_URL).mock(
            side_effect=httpx.ReadTimeout("timeout")
        )

        with OpenMeteoClient() as client:
            with pytest.raises(
                OpenMeteoRequestError,
                match="timed out",
            ):
                client.fetch_forecasts(
                    [LAGOS],
                    START_TIME,
                    END_TIME,
                )


def test_rejects_invalid_json():
    with respx.mock:
        respx.get(FORECAST_URL).mock(
            return_value=httpx.Response(
                200,
                content=b"not valid json",
            )
        )

        with OpenMeteoClient() as client:
            with pytest.raises(OpenMeteoResponseError):
                client.fetch_forecasts(
                    [LAGOS],
                    START_TIME,
                    END_TIME,
                )


@pytest.mark.parametrize(
    "payload",
    [
        None,
        "invalid",
        {},
        {"hourly": {}},
        {"hourly": {"time": "not-a-list"}},
        [forecast_response(), forecast_response()],
    ],
)
def test_rejects_invalid_response_structure(payload):
    with respx.mock:
        respx.get(FORECAST_URL).mock(
            return_value=httpx.Response(
                200,
                json=payload,
            )
        )

        with OpenMeteoClient() as client:
            with pytest.raises(OpenMeteoResponseError):
                client.fetch_forecasts(
                    [LAGOS],
                    START_TIME,
                    END_TIME,
                )


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), True])
def test_rejects_invalid_timeout(timeout):
    with pytest.raises(OpenMeteoConfigurationError):
        OpenMeteoClient(timeout=timeout)
