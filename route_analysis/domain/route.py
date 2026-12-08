from datetime import datetime
from dataclasses import dataclass

@dataclass(frozen=True)
class RouteCoordinate:
    latitude: float
    longitude: float


@dataclass(frozen=True)
class RouteProgressPoint:
    point_index: int
    distance_in_meters: float
    travel_time_in_seconds: float


@dataclass(frozen=True)
class RouteSection:
    start_point_index: int
    end_point_index: int
    section_type: str
    travel_mode: str | None = None


@dataclass(frozen=True)
class NormalizedRoute:
    distance_in_meters: float
    travel_time_in_seconds: float
    coordinates: tuple[RouteCoordinate, ...]
    progress: tuple[RouteProgressPoint, ...]
    sections: tuple[RouteSection, ...]

@dataclass(frozen=True)
class RouteCheckpoint:
    checkpoint_index: int
    distance_in_meters: float
    latitude: float
    longitude: float
    travel_time_in_seconds: float
    estimated_arrival_time: datetime