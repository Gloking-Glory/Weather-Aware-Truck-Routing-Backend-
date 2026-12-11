from datetime import datetime, timezone

import pytest

from route_analysis.domain.route import (
    NormalizedRoute,
    RouteCoordinate,
    RouteProgressPoint,
)
from route_analysis.domain.route_geometry import (
    METERS_PER_MILE,
    extract_route_segment_coordinates,
    generate_route_checkpoints,
    haversine_distance_meters,
)


DEPARTURE_TIME = datetime(
    2026, 12, 10, 8, 0, tzinfo=timezone.utc
)


@pytest.fixture
def normalized_route():
    return NormalizedRoute(
        distance_in_meters=120_000,
        travel_time_in_seconds=7_200,
        coordinates=(
            RouteCoordinate(6.5244, 3.3792),
            RouteCoordinate(6.9500, 3.6500),
            RouteCoordinate(7.3775, 3.9470),
        ),
        progress=(
            RouteProgressPoint(0, 0, 0),
            RouteProgressPoint(2, 120_000, 7_200),
        ),
        sections=(),
    )


def test_haversine_distance_returns_zero_for_same_coordinate():
    distance = haversine_distance_meters(
        6.5244, 3.3792,
        6.5244, 3.3792,
    )

    assert distance == 0


def test_haversine_distance_is_symmetric():
    first_to_second = haversine_distance_meters(
        6.5244, 3.3792,
        7.3775, 3.9470,
    )

    second_to_first = haversine_distance_meters(
        7.3775, 3.9470,
        6.5244, 3.3792,
    )

    assert first_to_second == pytest.approx(second_to_first)


def test_generates_checkpoints_at_requested_interval(
    normalized_route,
):
    checkpoints = generate_route_checkpoints(
        normalized_route,
        DEPARTURE_TIME,
        25,
    )

    expected_distances = [
        0,
        25 * METERS_PER_MILE,
        50 * METERS_PER_MILE,
        120_000,
    ]

    assert len(checkpoints) == 4

    for checkpoint, expected_distance in zip(
        checkpoints,
        expected_distances,
    ):
        assert checkpoint.distance_in_meters == pytest.approx(
            expected_distance
        )


def test_first_checkpoint_matches_route_origin(normalized_route):
    checkpoints = generate_route_checkpoints(
        normalized_route,
        DEPARTURE_TIME,
        25,
    )

    origin = checkpoints[0]

    assert origin.checkpoint_index == 0
    assert origin.distance_in_meters == 0
    assert origin.latitude == pytest.approx(6.5244)
    assert origin.longitude == pytest.approx(3.3792)
    assert origin.travel_time_in_seconds == 0
    assert origin.estimated_arrival_time == DEPARTURE_TIME


def test_last_checkpoint_matches_destination_and_route_duration(
    normalized_route,
):
    checkpoints = generate_route_checkpoints(
        normalized_route,
        DEPARTURE_TIME,
        25,
    )

    destination = checkpoints[-1]

    assert destination.distance_in_meters == 120_000
    assert destination.latitude == pytest.approx(7.3775)
    assert destination.longitude == pytest.approx(3.9470)
    assert destination.travel_time_in_seconds == 7_200
    assert destination.estimated_arrival_time == (
        DEPARTURE_TIME.replace(hour=10)
    )


def test_checkpoint_coordinates_are_interpolated(
    normalized_route,
):
    checkpoints = generate_route_checkpoints(
        normalized_route,
        DEPARTURE_TIME,
        25,
    )

    for checkpoint in checkpoints:
        assert -90 <= checkpoint.latitude <= 90
        assert -180 <= checkpoint.longitude <= 180

    # An intermediate checkpoint should not simply reuse an endpoint.
    assert checkpoints[1].latitude not in {
        normalized_route.coordinates[0].latitude,
        normalized_route.coordinates[-1].latitude,
    }


def test_checkpoint_arrival_times_increase_along_route(
    normalized_route,
):
    checkpoints = generate_route_checkpoints(
        normalized_route,
        DEPARTURE_TIME,
        25,
    )

    arrival_times = [
        checkpoint.estimated_arrival_time
        for checkpoint in checkpoints
    ]

    assert arrival_times == sorted(arrival_times)


def test_includes_destination_when_route_is_shorter_than_interval(
    normalized_route,
):
    short_route = NormalizedRoute(
        distance_in_meters=5_000,
        travel_time_in_seconds=600,
        coordinates=normalized_route.coordinates,
        progress=normalized_route.progress,
        sections=(),
    )

    checkpoints = generate_route_checkpoints(
        short_route,
        DEPARTURE_TIME,
        25,
    )

    assert len(checkpoints) == 2
    assert checkpoints[0].distance_in_meters == 0
    assert checkpoints[-1].distance_in_meters == 5_000


def test_does_not_duplicate_destination_when_interval_divides_route(
    normalized_route,
):
    exact_route = NormalizedRoute(
        distance_in_meters=25 * METERS_PER_MILE * 2,
        travel_time_in_seconds=7_200,
        coordinates=normalized_route.coordinates,
        progress=(
            RouteProgressPoint(0, 0, 0),
            RouteProgressPoint(2, 120_000, 7_200),
        ),
        sections=(),
    )

    checkpoints = generate_route_checkpoints(
        exact_route,
        DEPARTURE_TIME,
        25,
    )

    assert len(checkpoints) == 3
    assert checkpoints[-1].distance_in_meters == pytest.approx(
        exact_route.distance_in_meters
    )


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_accepts_supported_sampling_intervals(
    normalized_route,
    interval,
):
    checkpoints = generate_route_checkpoints(
        normalized_route,
        DEPARTURE_TIME,
        interval,
    )

    assert checkpoints[0].distance_in_meters == 0
    assert checkpoints[-1].distance_in_meters == 120_000


@pytest.mark.parametrize("interval", [0, 5, 15, 100, True])
def test_rejects_unsupported_sampling_intervals(
    normalized_route,
    interval,
):
    with pytest.raises(ValueError):
        generate_route_checkpoints(
            normalized_route,
            DEPARTURE_TIME,
            interval,
        )


def test_rejects_naive_departure_time(normalized_route):
    naive_departure = datetime(2026, 12, 10, 8, 0)

    with pytest.raises(ValueError, match="timezone-aware"):
        generate_route_checkpoints(
            normalized_route,
            naive_departure,
            25,
        )


def test_rejects_progress_that_does_not_start_at_zero(
    normalized_route,
):
    invalid_route = NormalizedRoute(
        distance_in_meters=120_000,
        travel_time_in_seconds=7_200,
        coordinates=normalized_route.coordinates,
        progress=(
            RouteProgressPoint(0, 100, 10),
            RouteProgressPoint(2, 120_000, 7_200),
        ),
        sections=(),
    )

    with pytest.raises(ValueError, match="start at zero"):
        generate_route_checkpoints(
            invalid_route,
            DEPARTURE_TIME,
            25,
        )


def test_extracts_complete_route_geometry_with_geojson_coordinate_order():
    route = NormalizedRoute(
        distance_in_meters=2_000,
        travel_time_in_seconds=1_200,
        coordinates=(
            RouteCoordinate(0, 0),
            RouteCoordinate(0, 1),
            RouteCoordinate(0, 2),
        ),
        progress=(
            RouteProgressPoint(0, 0, 0),
            RouteProgressPoint(2, 2_000, 1_200),
        ),
        sections=(),
    )

    coordinates = extract_route_segment_coordinates(
        route,
        0,
        2_000,
    )

    assert coordinates == [
        [0, 0],
        [1, 0],
        [2, 0],
    ]


def test_interpolates_segment_boundaries_and_preserves_middle_vertices():
    route = NormalizedRoute(
        distance_in_meters=2_000,
        travel_time_in_seconds=1_200,
        coordinates=(
            RouteCoordinate(0, 0),
            RouteCoordinate(0, 1),
            RouteCoordinate(0, 2),
        ),
        progress=(
            RouteProgressPoint(0, 0, 0),
            RouteProgressPoint(2, 2_000, 1_200),
        ),
        sections=(),
    )

    coordinates = extract_route_segment_coordinates(
        route,
        500,
        1_500,
    )

    assert coordinates[0] == pytest.approx([0.5, 0])
    assert coordinates[1] == pytest.approx([1, 0])
    assert coordinates[2] == pytest.approx([1.5, 0])


def test_adjacent_segments_share_the_same_boundary_coordinate():
    route = NormalizedRoute(
        distance_in_meters=2_000,
        travel_time_in_seconds=1_200,
        coordinates=(
            RouteCoordinate(0, 0),
            RouteCoordinate(0, 1),
            RouteCoordinate(0, 2),
        ),
        progress=(
            RouteProgressPoint(0, 0, 0),
            RouteProgressPoint(2, 2_000, 1_200),
        ),
        sections=(),
    )

    first_segment = extract_route_segment_coordinates(
        route,
        0,
        1_000,
    )
    second_segment = extract_route_segment_coordinates(
        route,
        1_000,
        2_000,
    )

    assert first_segment[-1] == pytest.approx(
        second_segment[0]
    )
    assert first_segment[0] == [0, 0]
    assert second_segment[-1] == [2, 0]


@pytest.mark.parametrize(
    ("start_distance", "end_distance"),
    [
        (-1, 500),
        (500, 120_001),
        (1_000, 1_000),
        (1_500, 500),
        (float("nan"), 1_000),
        (0, float("inf")),
        (True, 1_000),
    ],
)
def test_rejects_invalid_segment_distance_ranges(
    normalized_route,
    start_distance,
    end_distance,
):
    with pytest.raises(ValueError):
        extract_route_segment_coordinates(
            normalized_route,
            start_distance,
            end_distance,
        )


def test_accepts_destination_distance_with_floating_point_rounding(
    normalized_route,
):
    route_distance = 1_908_758.1779365067

    route = NormalizedRoute(
        distance_in_meters=route_distance,
        travel_time_in_seconds=normalized_route.travel_time_in_seconds,
        coordinates=normalized_route.coordinates,
        progress=normalized_route.progress,
        sections=(),
    )

    # Reproduce the metres -> miles -> metres conversion used by
    # response_mapping.py when serializing the final risk segment.
    converted_end_distance = (
        route_distance / METERS_PER_MILE
    ) * METERS_PER_MILE

    # Confirm that this value reproduces the floating-point overshoot.
    assert converted_end_distance > route_distance

    coordinates = extract_route_segment_coordinates(
        route,
        0,
        converted_end_distance,
    )

    # The final coordinate must still be the actual route destination.
    assert coordinates[-1] == [
        route.coordinates[-1].longitude,
        route.coordinates[-1].latitude,
    ]