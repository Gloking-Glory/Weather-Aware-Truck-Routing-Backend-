import math
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from types import TracebackType
from typing import Any, Self

import httpx

from route_analysis.domain.route import RouteCoordinate


OPEN_METEO_BASE_URL = "https://api.open-meteo.com"
OPEN_METEO_FORECAST_ENDPOINT = "/v1/forecast"

OPEN_METEO_HOURLY_VARIABLES = (
    "temperature_2m",
    "wind_speed_10m",
    "rain",
    "showers",
    "snowfall",
    "precipitation_probability",
    "visibility",
    "weather_code",
)

MAX_LOCATIONS_PER_REQUEST = 20


class OpenMeteoError(Exception):
    """Base exception for Open-Meteo errors."""


class OpenMeteoConfigurationError(OpenMeteoError):
    """Raised when Open-Meteo client configuration is invalid."""


class OpenMeteoRequestError(OpenMeteoError):
    """Raised when an Open-Meteo HTTP request fails."""


class OpenMeteoResponseError(OpenMeteoError):
    """Raised when Open-Meteo returns an unexpected response."""


class OpenMeteoClient:
    """HTTP client for the Open-Meteo Forecast API."""

    def __init__(self, timeout: float = 15.0) -> None:
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise OpenMeteoConfigurationError(
                "Open-Meteo timeout must be a finite positive number."
            )

        self._client = httpx.Client(
            base_url=OPEN_METEO_BASE_URL,
            timeout=timeout,
            headers={"Accept": "application/json"},
        )

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def fetch_forecasts(
        self,
        locations: Sequence[RouteCoordinate],
        start_time: datetime,
        end_time: datetime,
    ) -> list[dict[str, Any]]:
        """
        Fetch hourly forecasts for multiple coordinates.

        Results preserve the order of the supplied locations. Large location
        collections are split into smaller HTTP requests.
        """

        if not locations:
            raise OpenMeteoRequestError(
                "At least one forecast location is required."
            )

        self._validate_time_range(start_time, end_time)

        for location in locations:
            self._validate_location(location)

        start_hour = self._format_hour(start_time, round_up=False)
        end_hour = self._format_hour(end_time, round_up=True)

        results = []

        for offset in range(
            0,
            len(locations),
            MAX_LOCATIONS_PER_REQUEST,
        ):
            batch = locations[
                offset:offset + MAX_LOCATIONS_PER_REQUEST
            ]

            batch_results = self._fetch_batch(
                batch,
                start_hour,
                end_hour,
            )

            results.extend(batch_results)

        return results

    def _fetch_batch(
        self,
        locations: Sequence[RouteCoordinate],
        start_hour: str,
        end_hour: str,
    ) -> list[dict[str, Any]]:
        """Fetch and validate one batch of forecast locations."""

        latitude_values = ",".join(
            str(location.latitude)
            for location in locations
        )

        longitude_values = ",".join(
            str(location.longitude)
            for location in locations
        )

        params = {
            "latitude": latitude_values,
            "longitude": longitude_values,
            "hourly": ",".join(OPEN_METEO_HOURLY_VARIABLES),
            "temperature_unit": "fahrenheit",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "GMT",
            "timeformat": "iso8601",
            "start_hour": start_hour,
            "end_hour": end_hour,
        }

        try:
            response = self._client.get(
                OPEN_METEO_FORECAST_ENDPOINT,
                params=params,
            )

        except httpx.TimeoutException:
            raise OpenMeteoRequestError(
                "Open-Meteo forecast request timed out."
            ) from None

        except httpx.RequestError:
            raise OpenMeteoRequestError(
                "Unable to connect to Open-Meteo."
            ) from None

        try:
            response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            raise OpenMeteoRequestError(
                f"Open-Meteo returned HTTP {exc.response.status_code}."
            ) from None

        try:
            data = response.json()

        except ValueError:
            raise OpenMeteoResponseError(
                "Open-Meteo returned invalid JSON."
            ) from None

        if isinstance(data, dict):
            if len(locations) != 1:
                raise OpenMeteoResponseError(
                    "Open-Meteo returned one location for a multi-location request."
                )

            location_results = [data]

        elif isinstance(data, list):
            location_results = data

        else:
            raise OpenMeteoResponseError(
                "Open-Meteo response must be an object or a list."
            )

        if len(location_results) != len(locations):
            raise OpenMeteoResponseError(
                "Open-Meteo returned an unexpected number of locations."
            )

        for result in location_results:
            if (
                not isinstance(result, dict)
                or not isinstance(result.get("hourly"), dict)
                or not isinstance(result["hourly"].get("time"), list)
            ):
                raise OpenMeteoResponseError(
                    "Open-Meteo returned an invalid hourly forecast structure."
                )

        return location_results

    @staticmethod
    def _validate_location(location: RouteCoordinate) -> None:
        """Validate a forecast coordinate."""

        if not isinstance(location, RouteCoordinate):
            raise OpenMeteoRequestError(
                "Forecast locations must be RouteCoordinate objects."
            )

        latitude = location.latitude
        longitude = location.longitude

        for value in (latitude, longitude):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise OpenMeteoRequestError(
                    "Forecast coordinates must be finite numbers."
                )

        if not -90 <= latitude <= 90:
            raise OpenMeteoRequestError(
                "Forecast latitude must be between -90 and 90."
            )

        if not -180 <= longitude <= 180:
            raise OpenMeteoRequestError(
                "Forecast longitude must be between -180 and 180."
            )

    @staticmethod
    def _validate_time_range(
        start_time: datetime,
        end_time: datetime,
    ) -> None:
        """Require an ordered, timezone-aware forecast interval."""

        for value in (start_time, end_time):
            if (
                not isinstance(value, datetime)
                or value.tzinfo is None
                or value.utcoffset() is None
            ):
                raise OpenMeteoRequestError(
                    "Forecast times must be timezone-aware."
                )

        if end_time < start_time:
            raise OpenMeteoRequestError(
                "Forecast end time cannot be before start time."
            )

    @staticmethod
    def _format_hour(
        value: datetime,
        round_up: bool,
    ) -> str:
        """
        Convert a datetime to a UTC hourly boundary.

        Start times are rounded down. End times are rounded up so the
        requested interval is not accidentally shortened.
        """

        utc_value = value.astimezone(timezone.utc)

        rounded = utc_value.replace(
            minute=0,
            second=0,
            microsecond=0,
        )

        if round_up and rounded < utc_value:
            rounded += timedelta(hours=1)

        return rounded.strftime("%Y-%m-%dT%H:%M")
