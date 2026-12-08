import pytest
from rest_framework import status
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def valid_route_request():
    return {
        "origin": {
            "name": "Lagos, Nigeria",
            "latitude": 6.5244,
            "longitude": 3.3792,
        },
        "destination": {
            "name": "Ibadan, Nigeria",
            "latitude": 7.3775,
            "longitude": 3.947,
        },
        "departure_time": "2026-12-10T08:00:00.000Z",
        "load_weight_lbs": 35000,
        "sampling_interval_miles": 25,
    }


def test_invalid_route_request_returns_400(api_client):
    response = api_client.post(
        "/api/v1/routes/analyze/",
        data={"origin": {}},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "origin" in response.data


def test_valid_route_request_returns_501(
    api_client,
    valid_route_request,
):
    response = api_client.post(
        "/api/v1/routes/analyze/",
        data=valid_route_request,
        format="json",
    )

    assert response.status_code == status.HTTP_501_NOT_IMPLEMENTED
    assert response.data == {
        "detail": "Route analysis is not implemented yet."
    }


def test_route_analysis_rejects_get_request(api_client):
    response = api_client.get("/api/v1/routes/analyze/")

    assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED
