import math
from typing import Any

from route_analysis.domain.route import (
    NormalizedRoute,
    RouteCoordinate,
    RouteProgressPoint,
    RouteSection,
)


class TomTomNormalizationError(Exception):
    """Raised when a TomTom route cannot be normalized."""


def _require_number(value: Any, field: str) -> float:
    """Return a finite numeric value, rejecting booleans and other types."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TomTomNormalizationError(
            f"TomTom field '{field}' must be a number."
        )

    try:
        number = float(value)
    except OverflowError:
        raise TomTomNormalizationError(
            f"TomTom field '{field}' is outside the supported numeric range."
        ) from None

    if not math.isfinite(number):
        raise TomTomNormalizationError(
            f"TomTom field '{field}' must be finite."
        )

    return number


def normalize_tomtom_route(
    route: dict[str, Any],
) -> NormalizedRoute:
    """Convert one raw TomTom route into our provider-independent model."""

    if not isinstance(route, dict):
        raise TomTomNormalizationError(
            "TomTom route must be an object."
        )

    # 1. Extract and validate the route summary.
    summary = route.get("summary")

    if not isinstance(summary, dict):
        raise TomTomNormalizationError(
            "TomTom route is missing a valid summary."
        )

    route_distance = _require_number(
        summary.get("lengthInMeters"),
        "summary.lengthInMeters",
    )
    route_travel_time = _require_number(
        summary.get("travelTimeInSeconds"),
        "summary.travelTimeInSeconds",
    )

    if route_distance <= 0 or route_travel_time <= 0:
        raise TomTomNormalizationError(
            "TomTom route distance and travel time must be positive."
        )

    # 2. Extract geometry from the route's legs.
    legs = route.get("legs")

    if not isinstance(legs, list) or len(legs) != 1:
        raise TomTomNormalizationError(
            "TomTom route must contain exactly one leg."
        )

    leg = legs[0]

    if not isinstance(leg, dict):
        raise TomTomNormalizationError(
            "TomTom route leg must be an object."
        )

    points = leg.get("points")

    if not isinstance(points, list) or len(points) < 2:
        raise TomTomNormalizationError(
            "TomTom route must contain at least two geometry points."
        )

    coordinates = []

    for index, point in enumerate(points):
        if not isinstance(point, dict):
            raise TomTomNormalizationError(
                f"TomTom geometry point {index} must be an object."
            )

        latitude = _require_number(
            point.get("latitude"),
            f"legs[0].points[{index}].latitude",
        )
        longitude = _require_number(
            point.get("longitude"),
            f"legs[0].points[{index}].longitude",
        )

        if not -90 <= latitude <= 90:
            raise TomTomNormalizationError(
                f"TomTom geometry point {index} has an invalid latitude."
            )

        if not -180 <= longitude <= 180:
            raise TomTomNormalizationError(
                f"TomTom geometry point {index} has an invalid longitude."
            )

        coordinates.append(
            RouteCoordinate(
                latitude=latitude,
                longitude=longitude,
            )
        )

    # 3. Extract cumulative distance and travel-time progress.
    raw_progress = route.get("progress")

    if not isinstance(raw_progress, list) or not raw_progress:
        raise TomTomNormalizationError(
            "TomTom route is missing valid progress data."
        )

    progress = []

    for item in raw_progress:
        if not isinstance(item, dict):
            raise TomTomNormalizationError(
                "TomTom progress entry must be an object."
            )

        point_index = item.get("pointIndex")

        if (
            isinstance(point_index, bool)
            or not isinstance(point_index, int)
            or not 0 <= point_index < len(coordinates)
        ):
            raise TomTomNormalizationError(
                "TomTom progress contains an invalid point index."
            )

        progress_distance = _require_number(
            item.get("distanceInMeters"),
            "progress.distanceInMeters",
        )
        progress_travel_time = _require_number(
            item.get("travelTimeInSeconds"),
            "progress.travelTimeInSeconds",
        )

        if progress_distance < 0 or progress_travel_time < 0:
            raise TomTomNormalizationError(
                "TomTom progress values cannot be negative."
            )

        progress.append(
            RouteProgressPoint(
                point_index=point_index,
                distance_in_meters=progress_distance,
                travel_time_in_seconds=progress_travel_time,
            )
        )

    # TomTom documents progress entries for the first and last route points.
    if progress[0].point_index != 0:
        raise TomTomNormalizationError(
            "TomTom progress must start at point index 0."
        )

    if progress[-1].point_index != len(coordinates) - 1:
        raise TomTomNormalizationError(
            "TomTom progress must end at the final geometry point."
        )

    for previous, current in zip(progress, progress[1:]):
        if current.point_index <= previous.point_index:
            raise TomTomNormalizationError(
                "TomTom progress point indexes must be strictly increasing."
            )

        if current.distance_in_meters < previous.distance_in_meters:
            raise TomTomNormalizationError(
                "TomTom cumulative distance cannot decrease."
            )

        if current.travel_time_in_seconds < previous.travel_time_in_seconds:
            raise TomTomNormalizationError(
                "TomTom cumulative travel time cannot decrease."
            )

    # 4. Extract route sections. Sections are optional in the response.
    raw_sections = route.get("sections", [])

    if not isinstance(raw_sections, list):
        raise TomTomNormalizationError(
            "TomTom sections must be a list."
        )

    sections = []

    for item in raw_sections:
        if not isinstance(item, dict):
            raise TomTomNormalizationError(
                "TomTom section must be an object."
            )

        start_index = item.get("startPointIndex")
        end_index = item.get("endPointIndex")
        section_type = item.get("sectionType")
        travel_mode = item.get("travelMode")

        if (
            isinstance(start_index, bool)
            or not isinstance(start_index, int)
            or isinstance(end_index, bool)
            or not isinstance(end_index, int)
            or not 0 <= start_index <= end_index < len(coordinates)
        ):
            raise TomTomNormalizationError(
                "TomTom section contains invalid point indexes."
            )

        if not isinstance(section_type, str) or not section_type:
            raise TomTomNormalizationError(
                "TomTom section is missing a valid section type."
            )

        if (
            travel_mode is not None
            and (not isinstance(travel_mode, str) or not travel_mode)
        ):
            raise TomTomNormalizationError(
                "TomTom section travel mode must be a non-empty string."
            )

        sections.append(
            RouteSection(
                start_point_index=start_index,
                end_point_index=end_index,
                section_type=section_type,
                travel_mode=travel_mode,
            )
        )

    return NormalizedRoute(
        distance_in_meters=route_distance,
        travel_time_in_seconds=route_travel_time,
        coordinates=tuple(coordinates),
        progress=tuple(progress),
        sections=tuple(sections),
    )
