import math
from datetime import datetime, timedelta

from route_analysis.domain.route import (
    NormalizedRoute,
    RouteCheckpoint,
)


EARTH_RADIUS_IN_METERS = 6_371_000
METERS_PER_MILE = 1_609.344
ALLOWED_SAMPLING_INTERVALS = {10, 25, 50}


def haversine_distance_meters(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    """Calculate the great-circle distance between two coordinates."""

    latitude_a_rad = math.radians(latitude_a)
    latitude_b_rad = math.radians(latitude_b)

    latitude_difference = math.radians(latitude_b - latitude_a)
    longitude_difference = math.radians(longitude_b - longitude_a)

    haversine = (
        math.sin(latitude_difference / 2) ** 2
        + math.cos(latitude_a_rad)
        * math.cos(latitude_b_rad)
        * math.sin(longitude_difference / 2) ** 2
    )

    angular_distance = 2 * math.asin(
        math.sqrt(min(1.0, haversine))
    )

    return EARTH_RADIUS_IN_METERS * angular_distance


def _interpolate_progress_across_geometry(
    route: NormalizedRoute,
) -> list[tuple[float, float]]:
    """
    Interpolate cumulative distance and travel time for every geometry point.

    TomTom progress entries can be sparse. Intermediate values are estimated
    using each point's proportion of the geometry between progress anchors.
    """

    coordinates = route.coordinates
    progress = route.progress

    if len(coordinates) < 2 or len(progress) < 2:
        raise ValueError(
            "Route requires at least two coordinates and progress entries."
        )

    first_progress = progress[0]
    last_progress = progress[-1]

    if (
        first_progress.distance_in_meters != 0
        or first_progress.travel_time_in_seconds != 0
    ):
        raise ValueError(
            "Route progress must start at zero distance and travel time."
        )

    if (
        last_progress.distance_in_meters <= 0
        or last_progress.travel_time_in_seconds <= 0
    ):
        raise ValueError(
            "Final route progress must have positive distance and travel time."
        )

    # The route summary is the authoritative total. Scale sparse progress
    # values proportionally so the final geometry point matches that summary.
    distance_scale = (
        route.distance_in_meters / last_progress.distance_in_meters
    )
    time_scale = (
        route.travel_time_in_seconds
        / last_progress.travel_time_in_seconds
    )

    point_values: list[tuple[float, float] | None] = [
        None
    ] * len(coordinates)

    for previous, current in zip(progress, progress[1:]):
        start_index = previous.point_index
        end_index = current.point_index

        if end_index <= start_index:
            raise ValueError(
                "Progress point indexes must be strictly increasing."
            )

        # Measure the geometry between these two progress anchors.
        segment_lengths = [
            haversine_distance_meters(
                coordinates[index].latitude,
                coordinates[index].longitude,
                coordinates[index + 1].latitude,
                coordinates[index + 1].longitude,
            )
            for index in range(start_index, end_index)
        ]

        geometry_distance = sum(segment_lengths)

        if geometry_distance > 0:
            cumulative_geometry_distance = 0.0
            fractions = [0.0]

            for length in segment_lengths:
                cumulative_geometry_distance += length
                fractions.append(
                    cumulative_geometry_distance / geometry_distance
                )
        else:
            # Degenerate geometry: fall back to point-index proportions.
            point_count = end_index - start_index
            fractions = [
                offset / point_count
                for offset in range(point_count + 1)
            ]

        start_distance = previous.distance_in_meters * distance_scale
        end_distance = current.distance_in_meters * distance_scale

        start_time = previous.travel_time_in_seconds * time_scale
        end_time = current.travel_time_in_seconds * time_scale

        for offset, fraction in enumerate(fractions):
            point_index = start_index + offset

            point_values[point_index] = (
                start_distance
                + (end_distance - start_distance) * fraction,
                start_time
                + (end_time - start_time) * fraction,
            )

    if any(value is None for value in point_values):
        raise ValueError(
            "Progress data does not cover the complete route geometry."
        )

    return [
        value
        for value in point_values
        if value is not None
    ]


def _interpolate_checkpoint(
    route: NormalizedRoute,
    point_values: list[tuple[float, float]],
    target_distance: float,
) -> tuple[float, float, float]:
    """Return latitude, longitude and travel time at a route distance."""

    if target_distance <= 0:
        coordinate = route.coordinates[0]
        return (
            coordinate.latitude,
            coordinate.longitude,
            0.0,
        )

    if target_distance >= route.distance_in_meters:
        coordinate = route.coordinates[-1]
        return (
            coordinate.latitude,
            coordinate.longitude,
            route.travel_time_in_seconds,
        )

    for index in range(len(point_values) - 1):
        start_distance, start_time = point_values[index]
        end_distance, end_time = point_values[index + 1]

        if (
            start_distance <= target_distance <= end_distance
            and end_distance > start_distance
        ):
            fraction = (
                (target_distance - start_distance)
                / (end_distance - start_distance)
            )

            start_coordinate = route.coordinates[index]
            end_coordinate = route.coordinates[index + 1]

            latitude = (
                start_coordinate.latitude
                + (
                    end_coordinate.latitude
                    - start_coordinate.latitude
                ) * fraction
            )

            longitude = (
                start_coordinate.longitude
                + (
                    end_coordinate.longitude
                    - start_coordinate.longitude
                ) * fraction
            )

            travel_time = (
                start_time
                + (end_time - start_time) * fraction
            )

            return latitude, longitude, travel_time

    raise ValueError(
        "Could not locate the requested distance on the route geometry."
    )


def extract_route_segment_coordinates(
    route: NormalizedRoute,
    start_distance_in_meters: float,
    end_distance_in_meters: float,
) -> list[list[float]]:
    """
    Extract a section of the original route geometry by distance.

    The returned coordinates use GeoJSON order: [longitude, latitude].
    Exact boundary coordinates are interpolated where necessary, while
    original route vertices between the boundaries are preserved.
    """

    for distance in (
        start_distance_in_meters,
        end_distance_in_meters,
    ):
        if (
            isinstance(distance, bool)
            or not isinstance(distance, (int, float))
            or not math.isfinite(distance)
        ):
            raise ValueError(
                "Segment distances must be finite numbers."
            )

    # Normalise negligible floating-point differences at route boundaries.
    # Segment distances are converted from metres to miles and back during
    # response serialization, which can introduce tiny rounding differences.
    if math.isclose(
        start_distance_in_meters,
        0.0,
        rel_tol=0.0,
        abs_tol=1e-6,
    ):
        start_distance_in_meters = 0.0

    if math.isclose(
        end_distance_in_meters,
        route.distance_in_meters,
        rel_tol=1e-12,
        abs_tol=1e-6,
    ):
        end_distance_in_meters = route.distance_in_meters

    if (
        start_distance_in_meters < 0
        or end_distance_in_meters > route.distance_in_meters
        or start_distance_in_meters >= end_distance_in_meters
    ):
        raise ValueError(
            "Segment distances must define a valid range within the route."
        )

    point_values = _interpolate_progress_across_geometry(route)

    start_latitude, start_longitude, _ = _interpolate_checkpoint(
        route,
        point_values,
        start_distance_in_meters,
    )
    end_latitude, end_longitude, _ = _interpolate_checkpoint(
        route,
        point_values,
        end_distance_in_meters,
    )

    segment_coordinates = [
        [start_longitude, start_latitude],
    ]

    for coordinate, (distance, _) in zip(
        route.coordinates,
        point_values,
        strict=True,
    ):
        if (
            start_distance_in_meters
            < distance
            < end_distance_in_meters
        ):
            segment_coordinates.append(
                [coordinate.longitude, coordinate.latitude]
            )

    segment_coordinates.append(
        [end_longitude, end_latitude]
    )

    return segment_coordinates


def generate_route_checkpoints(
    route: NormalizedRoute,
    departure_time: datetime,
    sampling_interval_miles: int,
) -> tuple[RouteCheckpoint, ...]:
    """
    Generate checkpoints along a normalized route.

    Checkpoints start at the origin, follow the requested distance interval,
    and always include the destination.
    """

    if (
        departure_time.tzinfo is None
        or departure_time.utcoffset() is None
    ):
        raise ValueError("Departure time must be timezone-aware.")

    if (
        isinstance(sampling_interval_miles, bool)
        or sampling_interval_miles not in ALLOWED_SAMPLING_INTERVALS
    ):
        raise ValueError(
            "Sampling interval must be 10, 25, or 50 miles."
        )

    if route.distance_in_meters <= 0:
        raise ValueError("Route distance must be positive.")

    if route.travel_time_in_seconds <= 0:
        raise ValueError("Route travel time must be positive.")

    point_values = _interpolate_progress_across_geometry(route)

    interval_in_meters = (
        sampling_interval_miles * METERS_PER_MILE
    )

    target_distances = [0.0]
    next_distance = interval_in_meters

    while next_distance < route.distance_in_meters - 1e-6:
        target_distances.append(next_distance)
        next_distance += interval_in_meters

    # Always include the destination, including a final partial segment.
    if not math.isclose(
        target_distances[-1],
        route.distance_in_meters,
        abs_tol=1e-6,
    ):
        target_distances.append(route.distance_in_meters)

    checkpoints = []

    for index, distance in enumerate(target_distances):
        latitude, longitude, travel_time = _interpolate_checkpoint(
            route,
            point_values,
            distance,
        )

        checkpoints.append(
            RouteCheckpoint(
                checkpoint_index=index,
                distance_in_meters=distance,
                latitude=latitude,
                longitude=longitude,
                travel_time_in_seconds=travel_time,
                estimated_arrival_time=(
                    departure_time + timedelta(seconds=travel_time)
                ),
            )
        )

    return tuple(checkpoints)
