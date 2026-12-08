from datetime import datetime

import httpx
import pytest
import respx

from route_analysis.clients.tomtom import (
    TOMTOM_BASE_URL,
    TOMTOM_ROUTING_ENDPOINT,
    TomTomRequestError,
    TomTomResponseError,
    TomTomRoutingClient,
)


ORIGIN_LATITUDE = 6.5244
ORIGIN_LONGITUDE = 3.3792
DESTINATION_LATITUDE = 7.3775
DESTINATION_LONGITUDE = 3.947

DEPARTURE_TIME = datetime.fromisoformat(
    "2026-12-10T08:00:00+00:00"
)

ROUTE_PATH = (
    f"{TOMTOM_ROUTING_ENDPOINT}/"
    f"{ORIGIN_LATITUDE},{ORIGIN_LONGITUDE}:"
    f"{DESTINATION_LATITUDE},{DESTINATION_LONGITUDE}/json"
)

VALID_RESPONSE = {
    "routes": [
        {
            "summary": {
                "lengthInMeters": 120000,
                "travelTimeInSeconds": 7200,
            }
        }
    ]
}


@pytest.fixture
def client():
    routing_client = TomTomRoutingClient(
        api_key="test-api-key"
    )

    yield routing_client

    routing_client.close()


def test_calculate_routes_sends_correct_request(client):
    with respx.mock(base_url=TOMTOM_BASE_URL) as router:
        route = router.get(ROUTE_PATH).mock(
            return_value=httpx.Response(
                200,
                json=VALID_RESPONSE,
            )
        )

        result = client.calculate_routes(
            ORIGIN_LATITUDE,
            ORIGIN_LONGITUDE,
            DESTINATION_LATITUDE,
            DESTINATION_LONGITUDE,
            DEPARTURE_TIME,
        )

    assert result == VALID_RESPONSE
    assert route.called

    request = route.calls.last.request

    assert request.url.params["travelMode"] == "truck"
    assert request.url.params["maxAlternatives"] == "2"
    assert request.url.params["departAt"] == DEPARTURE_TIME.isoformat()
    assert request.url.params["routeRepresentation"] == "polyline"
    assert request.url.params["sectionType"] == "travelMode"

    assert request.url.params.get_list(
        "extendedRouteRepresentation"
    ) == ["distance", "travelTime"]

    assert request.url.params["key"] == "test-api-key"


def test_calculate_routes_rejects_invalid_coordinates(client):
    with pytest.raises(
        TomTomRequestError,
        match="latitude must be between -90 and 90",
    ):
        client.calculate_routes(
            95.0,
            ORIGIN_LONGITUDE,
            DESTINATION_LATITUDE,
            DESTINATION_LONGITUDE,
            DEPARTURE_TIME,
        )


def test_calculate_routes_rejects_naive_departure_time(client):
    naive_datetime = datetime(2026, 12, 10, 8, 0)

    with pytest.raises(
        TomTomRequestError,
        match="timezone-aware",
    ):
        client.calculate_routes(
            ORIGIN_LATITUDE,
            ORIGIN_LONGITUDE,
            DESTINATION_LATITUDE,
            DESTINATION_LONGITUDE,
            naive_datetime,
        )


def test_calculate_routes_handles_http_error(client):
    with respx.mock(base_url=TOMTOM_BASE_URL) as router:
        router.get(ROUTE_PATH).mock(
            return_value=httpx.Response(503)
        )

        with pytest.raises(
            TomTomRequestError,
            match="HTTP 503",
        ):
            client.calculate_routes(
                ORIGIN_LATITUDE,
                ORIGIN_LONGITUDE,
                DESTINATION_LATITUDE,
                DESTINATION_LONGITUDE,
                DEPARTURE_TIME,
            )


def test_calculate_routes_handles_invalid_json(client):
    with respx.mock(base_url=TOMTOM_BASE_URL) as router:
        router.get(ROUTE_PATH).mock(
            return_value=httpx.Response(
                200,
                content=b"not valid json",
            )
        )

        with pytest.raises(
            TomTomResponseError,
            match="invalid JSON",
        ):
            client.calculate_routes(
                ORIGIN_LATITUDE,
                ORIGIN_LONGITUDE,
                DESTINATION_LATITUDE,
                DESTINATION_LONGITUDE,
                DEPARTURE_TIME,
            )


def test_calculate_routes_rejects_response_without_routes(client):
    with respx.mock(base_url=TOMTOM_BASE_URL) as router:
        router.get(ROUTE_PATH).mock(
            return_value=httpx.Response(
                200,
                json={"message": "No routes found"},
            )
        )

        with pytest.raises(
            TomTomResponseError,
            match="does not contain any routes",
        ):
            client.calculate_routes(
                ORIGIN_LATITUDE,
                ORIGIN_LONGITUDE,
                DESTINATION_LATITUDE,
                DESTINATION_LONGITUDE,
                DEPARTURE_TIME,
            )

def test_calculate_routes_handles_timeout(client):
    with respx.mock(base_url=TOMTOM_BASE_URL) as router:
        router.get(ROUTE_PATH).mock(
            side_effect=httpx.TimeoutException("Request timed out")
        )

        with pytest.raises(
            TomTomRequestError,
            match="timed out",
        ):
            client.calculate_routes(
                ORIGIN_LATITUDE,
                ORIGIN_LONGITUDE,
                DESTINATION_LATITUDE,
                DESTINATION_LONGITUDE,
                DEPARTURE_TIME,
            )

def test_calculate_routes_handles_network_error(client):
    with respx.mock(base_url=TOMTOM_BASE_URL) as router:
        router.get(ROUTE_PATH).mock(
            side_effect=httpx.ConnectError("Connection failed")
        )

        with pytest.raises(
            TomTomRequestError,
            match="Unable to connect",
        ):
            client.calculate_routes(
                ORIGIN_LATITUDE,
                ORIGIN_LONGITUDE,
                DESTINATION_LATITUDE,
                DESTINATION_LONGITUDE,
                DEPARTURE_TIME,
            )

def test_calculate_routes_rejects_empty_routes(client):
    with respx.mock(base_url=TOMTOM_BASE_URL) as router:
        router.get(ROUTE_PATH).mock(
            return_value=httpx.Response(
                200,
                json={"routes": []},
            )
        )

        with pytest.raises(
            TomTomResponseError,
            match="does not contain any routes",
        ):
            client.calculate_routes(
                ORIGIN_LATITUDE,
                ORIGIN_LONGITUDE,
                DESTINATION_LATITUDE,
                DESTINATION_LONGITUDE,
                DEPARTURE_TIME,
            )

def test_calculate_routes_rejects_invalid_route_item(client):
    with respx.mock(base_url=TOMTOM_BASE_URL) as router:
        router.get(ROUTE_PATH).mock(
            return_value=httpx.Response(
                200,
                json={"routes": ["invalid route"]},
            )
        )

        with pytest.raises(
            TomTomResponseError,
            match="invalid route",
        ):
            client.calculate_routes(
                ORIGIN_LATITUDE,
                ORIGIN_LONGITUDE,
                DESTINATION_LATITUDE,
                DESTINATION_LONGITUDE,
                DEPARTURE_TIME,
            )

def test_client_closes_when_exiting_context_manager():
    with TomTomRoutingClient(api_key="test-api-key") as client:
        assert not client._client.is_closed

    assert client._client.is_closed