from datetime import datetime
from types import TracebackType
from typing import Any, Self

import math
import httpx


TOMTOM_BASE_URL = "https://api.tomtom.com"
TOMTOM_ROUTING_ENDPOINT = "/routing/1/calculateRoute"


class TomTomError(Exception):
    """Base exception for TomTom routing errors."""


class TomTomConfigurationError(TomTomError):
    """Raised when TomTom configuration is invalid."""


class TomTomRequestError(TomTomError):
    """Raised when the TomTom request fails."""


class TomTomResponseError(TomTomError):
    """Raised when TomTom returns an unexpected response."""


class TomTomRoutingClient:
    """HTTP client for the TomTom Routing API."""

    def __init__(
        self,
        api_key: str,
        timeout: float = 15.0,
    ) -> None:
        if not api_key or not api_key.strip():
            raise TomTomConfigurationError(
                "TomTom API key is required."
            )

        if not math.isfinite(timeout) or timeout <= 0:
            raise TomTomConfigurationError(
                "TomTom timeout must be a finite positive number."
            )

        self._client = httpx.Client(
            base_url=TOMTOM_BASE_URL,
            timeout=timeout,
            headers={
                "Accept": "application/json",
            },
        )

        self._api_key = api_key.strip()

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()

    def __enter__(self) -> Self:
        """Allow the client to be used as a context manager."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the HTTP client when leaving the context."""
        self.close()

    def calculate_routes(
        self,
        origin_latitude: float,
        origin_longitude: float,
        destination_latitude: float,
        destination_longitude: float,
        departure_time: datetime,
    ) -> dict[str, Any]:
        self._validate_coordinates(
            origin_latitude,
            origin_longitude,
            "Origin",
        )

        self._validate_coordinates(
            destination_latitude,
            destination_longitude,
            "Destination",
        )

        if (
            departure_time.tzinfo is None
            or departure_time.utcoffset() is None
        ):
            raise TomTomRequestError(
                "Departure time must be timezone-aware."
            )

        route_coordinates = (
            f"{origin_latitude},{origin_longitude}:"
            f"{destination_latitude},{destination_longitude}"
        )

        endpoint = (
            f"{TOMTOM_ROUTING_ENDPOINT}/"
            f"{route_coordinates}/json"
        )

        try:
            response = self._client.get(
                endpoint,
                params=[
                    ("key", self._api_key),
                    ("travelMode", "truck"),
                    ("maxAlternatives", 2),
                    ("departAt", departure_time.isoformat()),
                    ("routeRepresentation", "polyline"),
                    ("extendedRouteRepresentation", "distance"),
                    ("extendedRouteRepresentation", "travelTime"),
                    ("sectionType", "travelMode"),
                ],
            )

        except httpx.TimeoutException:
            raise TomTomRequestError(
                "TomTom routing request timed out."
            ) from None

        except httpx.RequestError:
            raise TomTomRequestError(
                "Unable to connect to TomTom routing service."
            ) from None

        try:
            response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            raise TomTomRequestError(
                f"TomTom returned HTTP {exc.response.status_code}."
            ) from None

        try:
            data = response.json()

        except ValueError:
            raise TomTomResponseError(
                "TomTom returned an invalid JSON response."
            ) from None

        if (
            not isinstance(data, dict)
            or not isinstance(data.get("routes"), list)
            or not data["routes"]
        ):
            raise TomTomResponseError(
                "TomTom response does not contain any routes."
            )

        if not all(isinstance(route, dict) for route in data["routes"]):
            raise TomTomResponseError(
                "TomTom response contains an invalid route."
            )

        return data

    @staticmethod
    def _validate_coordinates(
        latitude: float,
        longitude: float,
        location: str,
    ) -> None:
        """Validate latitude and longitude values."""

        if not math.isfinite(latitude) or not math.isfinite(longitude):
            raise TomTomRequestError(
                f"{location} coordinates must be finite numbers."
            )

        if not -90 <= latitude <= 90:
            raise TomTomRequestError(
                f"{location} latitude must be between -90 and 90."
            )

        if not -180 <= longitude <= 180:
            raise TomTomRequestError(
                f"{location} longitude must be between -180 and 180."
            )
