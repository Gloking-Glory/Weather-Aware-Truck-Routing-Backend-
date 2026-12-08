import copy

import pytest

from route_analysis.clients.tomtom_normalizer import (
    TomTomNormalizationError,
    normalize_tomtom_route,
)
from route_analysis.domain.route import (
    NormalizedRoute,
    RouteCoordinate,
    RouteProgressPoint,
    RouteSection,
)


VALID_ROUTE = {
    "summary": {
        "lengthInMeters": 120000,
        "travelTimeInSeconds": 7200,
    },
    "legs": [
        {
            "points": [
                {"latitude": 6.5244, "longitude": 3.3792},
                {"latitude": 6.6000, "longitude": 3.4200},
                {"latitude": 7.3775, "longitude": 3.9470},
            ]
        }
    ],
    "progress": [
        {
            "pointIndex": 0,
            "distanceInMeters": 0,
            "travelTimeInSeconds": 0,
        },
        {
            "pointIndex": 2,
            "distanceInMeters": 120000,
            "travelTimeInSeconds": 7200,
        },
    ],
    "sections": [
        {
            "startPointIndex": 0,
            "endPointIndex": 2,
            "sectionType": "TRAVEL_MODE",
            "travelMode": "truck",
        }
    ],
}


def test_normalize_tomtom_route_returns_normalized_route():
    result = normalize_tomtom_route(VALID_ROUTE)

    assert isinstance(result, NormalizedRoute)

    assert result.distance_in_meters == 120000
    assert result.travel_time_in_seconds == 7200

    assert result.coordinates == (
        RouteCoordinate(latitude=6.5244, longitude=3.3792),
        RouteCoordinate(latitude=6.6000, longitude=3.4200),
        RouteCoordinate(latitude=7.3775, longitude=3.9470),
    )

    assert result.progress == (
        RouteProgressPoint(
            point_index=0,
            distance_in_meters=0,
            travel_time_in_seconds=0,
        ),
        RouteProgressPoint(
            point_index=2,
            distance_in_meters=120000,
            travel_time_in_seconds=7200,
        ),
    )

    assert result.sections == (
        RouteSection(
            start_point_index=0,
            end_point_index=2,
            section_type="TRAVEL_MODE",
            travel_mode="truck",
        ),
    )


def test_normalize_tomtom_route_preserves_summary_values():
    route = copy.deepcopy(VALID_ROUTE)

    # Deliberately use different final progress values to ensure that
    # route totals always come from the route summary.
    route["progress"][-1]["distanceInMeters"] = 119900
    route["progress"][-1]["travelTimeInSeconds"] = 7190

    result = normalize_tomtom_route(route)

    assert result.distance_in_meters == 120000
    assert result.travel_time_in_seconds == 7200
    assert result.progress[-1].distance_in_meters == 119900
    assert result.progress[-1].travel_time_in_seconds == 7190


def test_normalize_tomtom_route_preserves_coordinate_order():
    result = normalize_tomtom_route(VALID_ROUTE)

    assert result.coordinates[0] == RouteCoordinate(6.5244, 3.3792)
    assert result.coordinates[-1] == RouteCoordinate(7.3775, 3.9470)


def test_normalize_tomtom_route_allows_missing_sections():
    route = copy.deepcopy(VALID_ROUTE)
    route.pop("sections")

    result = normalize_tomtom_route(route)

    assert result.sections == ()


@pytest.mark.parametrize(
    "route",
    [
        None,
        [],
        "invalid",
    ],
)
def test_normalize_tomtom_route_rejects_invalid_route_object(route):
    with pytest.raises(
        TomTomNormalizationError,
        match="route must be an object",
    ):
        normalize_tomtom_route(route)


def test_normalize_tomtom_route_rejects_missing_summary():
    route = copy.deepcopy(VALID_ROUTE)
    route.pop("summary")

    with pytest.raises(
        TomTomNormalizationError,
        match="missing a valid summary",
    ):
        normalize_tomtom_route(route)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("lengthInMeters", 0),
        ("lengthInMeters", -100),
        ("travelTimeInSeconds", 0),
        ("travelTimeInSeconds", -10),
        ("lengthInMeters", True),
        ("travelTimeInSeconds", float("inf")),
        ("lengthInMeters", float("nan")),
    ],
)
def test_normalize_tomtom_route_rejects_invalid_summary_values(
    field,
    value,
):
    route = copy.deepcopy(VALID_ROUTE)
    route["summary"][field] = value

    with pytest.raises(TomTomNormalizationError):
        normalize_tomtom_route(route)


def test_normalize_tomtom_route_rejects_multiple_legs():
    route = copy.deepcopy(VALID_ROUTE)
    route["legs"].append(copy.deepcopy(route["legs"][0]))

    with pytest.raises(
        TomTomNormalizationError,
        match="exactly one leg",
    ):
        normalize_tomtom_route(route)


def test_normalize_tomtom_route_rejects_missing_geometry_points():
    route = copy.deepcopy(VALID_ROUTE)
    route["legs"][0]["points"] = []

    with pytest.raises(
        TomTomNormalizationError,
        match="at least two geometry points",
    ):
        normalize_tomtom_route(route)


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [
        (91, 3.5),
        (-91, 3.5),
        (6.5, 181),
        (6.5, -181),
        (float("nan"), 3.5),
        (6.5, float("inf")),
        (True, 3.5),
    ],
)
def test_normalize_tomtom_route_rejects_invalid_coordinates(
    latitude,
    longitude,
):
    route = copy.deepcopy(VALID_ROUTE)
    route["legs"][0]["points"][0] = {
        "latitude": latitude,
        "longitude": longitude,
    }

    with pytest.raises(TomTomNormalizationError):
        normalize_tomtom_route(route)


def test_normalize_tomtom_route_rejects_missing_progress():
    route = copy.deepcopy(VALID_ROUTE)
    route.pop("progress")

    with pytest.raises(
        TomTomNormalizationError,
        match="missing valid progress data",
    ):
        normalize_tomtom_route(route)


def test_normalize_tomtom_route_rejects_progress_outside_geometry():
    route = copy.deepcopy(VALID_ROUTE)
    route["progress"][1]["pointIndex"] = 3

    with pytest.raises(
        TomTomNormalizationError,
        match="invalid point index",
    ):
        normalize_tomtom_route(route)


def test_normalize_tomtom_route_rejects_progress_indexes_out_of_order():
    route = copy.deepcopy(VALID_ROUTE)
    route["progress"] = [
        {
            "pointIndex": 0,
            "distanceInMeters": 0,
            "travelTimeInSeconds": 0,
        },
        {
            "pointIndex": 2,
            "distanceInMeters": 60000,
            "travelTimeInSeconds": 3600,
        },
        {
            "pointIndex": 1,
            "distanceInMeters": 90000,
            "travelTimeInSeconds": 5000,
        },
        {
            "pointIndex": 2,
            "distanceInMeters": 120000,
            "travelTimeInSeconds": 7200,
        },
    ]

    with pytest.raises(
        TomTomNormalizationError,
        match="point indexes must be strictly increasing",
    ):
        normalize_tomtom_route(route)


def test_normalize_tomtom_route_rejects_progress_that_does_not_start_at_zero():
    route = copy.deepcopy(VALID_ROUTE)
    route["progress"][0]["pointIndex"] = 1

    with pytest.raises(
        TomTomNormalizationError,
        match="must start at point index 0",
    ):
        normalize_tomtom_route(route)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("distanceInMeters", -1),
        ("travelTimeInSeconds", -1),
        ("distanceInMeters", True),
        ("travelTimeInSeconds", float("nan")),
    ],
)
def test_normalize_tomtom_route_rejects_invalid_progress_values(
    field,
    value,
):
    route = copy.deepcopy(VALID_ROUTE)
    route["progress"][0][field] = value

    with pytest.raises(TomTomNormalizationError):
        normalize_tomtom_route(route)


def test_normalize_tomtom_route_rejects_decreasing_progress_distance():
    route = copy.deepcopy(VALID_ROUTE)
    route["progress"][1]["distanceInMeters"] = 100000

    route["progress"].insert(
        1,
        {
            "pointIndex": 1,
            "distanceInMeters": 110000,
            "travelTimeInSeconds": 5000,
        },
    )

    with pytest.raises(
        TomTomNormalizationError,
        match="cumulative distance cannot decrease",
    ):
        normalize_tomtom_route(route)


def test_normalize_tomtom_route_rejects_decreasing_progress_time():
    route = copy.deepcopy(VALID_ROUTE)
    route["progress"] = [
        {
            "pointIndex": 0,
            "distanceInMeters": 0,
            "travelTimeInSeconds": 0,
        },
        {
            "pointIndex": 1,
            "distanceInMeters": 60000,
            "travelTimeInSeconds": 5000,
        },
        {
            "pointIndex": 2,
            "distanceInMeters": 120000,
            "travelTimeInSeconds": 4000,
        },
    ]

    with pytest.raises(
        TomTomNormalizationError,
        match="cumulative travel time cannot decrease",
    ):
        normalize_tomtom_route(route)


def test_normalize_tomtom_route_rejects_non_monotonic_progress():
    route = copy.deepcopy(VALID_ROUTE)
    route["progress"] = [
        {
            "pointIndex": 0,
            "distanceInMeters": 0,
            "travelTimeInSeconds": 0,
        },
        {
            "pointIndex": 1,
            "distanceInMeters": 70000,
            "travelTimeInSeconds": 4000,
        },
        {
            "pointIndex": 2,
            "distanceInMeters": 60000,
            "travelTimeInSeconds": 7200,
        },
    ]

    with pytest.raises(
        TomTomNormalizationError,
        match="cumulative distance cannot decrease",
    ):
        normalize_tomtom_route(route)


def test_normalize_tomtom_route_rejects_invalid_section_indexes():
    route = copy.deepcopy(VALID_ROUTE)
    route["sections"][0]["endPointIndex"] = 3

    with pytest.raises(
        TomTomNormalizationError,
        match="invalid point indexes",
    ):
        normalize_tomtom_route(route)


def test_normalize_tomtom_route_rejects_invalid_section_type():
    route = copy.deepcopy(VALID_ROUTE)
    route["sections"][0]["sectionType"] = ""

    with pytest.raises(
        TomTomNormalizationError,
        match="section type",
    ):
        normalize_tomtom_route(route)


def test_normalize_tomtom_route_rejects_invalid_travel_mode():
    route = copy.deepcopy(VALID_ROUTE)
    route["sections"][0]["travelMode"] = 123

    with pytest.raises(
        TomTomNormalizationError,
        match="travel mode",
    ):
        normalize_tomtom_route(route)
