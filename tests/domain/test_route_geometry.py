from datetime import datetime, timezone

import pytest

from route_analysis.domain.route import (
    NormalizedRoute,
    RouteCoordinate,
    RouteProgressPoint,
)
from route_analysis.domain.route_geometry import (
    METERS_PER_MILE,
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
