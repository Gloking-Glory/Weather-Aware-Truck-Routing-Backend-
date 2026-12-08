import math

import pytest

from route_analysis.api.serializers import (
    RouteAnalysisRequestSerializer,
)


@pytest.fixture
def valid_request():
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


def test_valid_request_is_accepted(valid_request):
    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert serializer.is_valid(), serializer.errors


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_allowed_sampling_intervals_are_accepted(valid_request, interval):
    valid_request["sampling_interval_miles"] = interval

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert serializer.is_valid(), serializer.errors


@pytest.mark.parametrize("interval", [0, 5, 15, 30, 100])
def test_invalid_sampling_intervals_are_rejected(valid_request, interval):
    valid_request["sampling_interval_miles"] = interval

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert "sampling_interval_miles" in serializer.errors


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("latitude", 91),
        ("latitude", -91),
        ("longitude", 181),
        ("longitude", -181),
    ],
)
def test_invalid_coordinates_are_rejected(valid_request, field, value):
    valid_request["origin"][field] = value

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert "origin" in serializer.errors


def test_identical_origin_and_destination_are_rejected(valid_request):
    valid_request["destination"]["latitude"] = (
        valid_request["origin"]["latitude"]
    )
    valid_request["destination"]["longitude"] = (
        valid_request["origin"]["longitude"]
    )

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert "destination" in serializer.errors


@pytest.mark.parametrize(
    "departure_time",
    [
        "2026-12-10T08:00:00",
        "2026-12-10 08:00:00",
    ],
)
def test_timezone_naive_departure_is_rejected(valid_request, departure_time):
    valid_request["departure_time"] = departure_time

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert "departure_time" in serializer.errors


@pytest.mark.parametrize(
    "departure_time",
    [
        "not-a-date",
        "2026-99-99T08:00:00Z",
    ],
)
def test_invalid_departure_datetime_is_rejected(
    valid_request,
    departure_time,
):
    valid_request["departure_time"] = departure_time

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert "departure_time" in serializer.errors


@pytest.mark.parametrize("weight", [0, -100])
def test_non_positive_load_weight_is_rejected(valid_request, weight):
    valid_request["load_weight_lbs"] = weight

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert "load_weight_lbs" in serializer.errors


def test_unknown_top_level_field_is_rejected(valid_request):
    valid_request["unexpected"] = "value"

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert "unexpected" in serializer.errors


def test_unknown_location_field_is_rejected(valid_request):
    valid_request["origin"]["country"] = "Nigeria"

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert "origin" in serializer.errors


def test_missing_required_field_is_rejected(valid_request):
    del valid_request["load_weight_lbs"]

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert "load_weight_lbs" in serializer.errors


@pytest.mark.parametrize(
    "coordinate",
    [math.nan, math.inf, -math.inf],
)
def test_non_finite_latitude_is_rejected(valid_request, coordinate):
    valid_request["origin"]["latitude"] = coordinate

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert "origin" in serializer.errors
    assert "latitude" in serializer.errors["origin"]


@pytest.mark.parametrize(
    "coordinate",
    [math.nan, math.inf, -math.inf],
)
def test_non_finite_longitude_is_rejected(valid_request, coordinate):
    valid_request["origin"]["longitude"] = coordinate

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert "origin" in serializer.errors
    assert "longitude" in serializer.errors["origin"]


def test_timezone_offset_departure_is_accepted(valid_request):
    valid_request["departure_time"] = "2026-12-10T08:00:00+01:00"

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert serializer.is_valid(), serializer.errors


def test_empty_origin_name_is_rejected(valid_request):
    valid_request["origin"]["name"] = ""

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert "name" in serializer.errors["origin"]


def test_empty_destination_name_is_rejected(valid_request):
    valid_request["destination"]["name"] = ""

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert "name" in serializer.errors["destination"]


@pytest.mark.parametrize("location_field", ["origin", "destination"])
def test_missing_location_is_rejected(valid_request, location_field):
    del valid_request[location_field]

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert location_field in serializer.errors


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("load_weight_lbs", 35000.5),
        ("sampling_interval_miles", 25.5),
    ],
)
def test_decimal_integer_fields_are_rejected(valid_request, field, value):
    valid_request[field] = value

    serializer = RouteAnalysisRequestSerializer(data=valid_request)

    assert not serializer.is_valid()
    assert field in serializer.errors
