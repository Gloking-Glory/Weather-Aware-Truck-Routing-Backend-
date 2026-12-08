import math
from dataclasses import dataclass
from enum import Enum
from typing import Sequence

from route_analysis.domain.risk import (
    RiskAssessmentStatus,
    RiskLevel,
    WeatherRiskAssessment,
)
from route_analysis.domain.route_risk import RouteRiskAnalysis


class RecommendationStatus(str, Enum):
    RECOMMENDED = "RECOMMENDED"
    NO_SAFE_ROUTE = "NO_SAFE_ROUTE"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


@dataclass(frozen=True)
class RouteRecommendationCandidate:
    """The information needed to evaluate one route for recommendation."""

    route_id: str
    duration_in_seconds: float
    risk_analysis: RouteRiskAnalysis
    arrival_assessment: WeatherRiskAssessment


@dataclass(frozen=True)
class RouteRecommendation:
    """The outcome of comparing the available route candidates."""

    status: RecommendationStatus
    recommended_route_id: str | None


def _validate_candidates(
    candidates: Sequence[RouteRecommendationCandidate],
) -> None:
    """Validate candidate data before comparing routes."""

    if not isinstance(candidates, (list, tuple)):
        raise ValueError("Candidates must be a list or tuple.")

    if not candidates:
        raise ValueError("At least one route candidate is required.")

    seen_route_ids = set()

    for candidate in candidates:
        if not isinstance(candidate, RouteRecommendationCandidate):
            raise ValueError(
                "Every candidate must be a RouteRecommendationCandidate."
            )

        if (
            not isinstance(candidate.route_id, str)
            or not candidate.route_id.strip()
        ):
            raise ValueError("Route IDs must be non-empty strings.")

        if candidate.route_id in seen_route_ids:
            raise ValueError("Route IDs must be unique.")

        seen_route_ids.add(candidate.route_id)

        duration = candidate.duration_in_seconds

        if (
            isinstance(duration, bool)
            or not isinstance(duration, (int, float))
            or not math.isfinite(duration)
            or duration <= 0
        ):
            raise ValueError(
                "Route duration must be a finite positive number."
            )

        if not isinstance(candidate.risk_analysis, RouteRiskAnalysis):
            raise ValueError(
                "Every candidate must contain a RouteRiskAnalysis."
            )

        if not candidate.risk_analysis.segments:
            raise ValueError("Route risk analysis must contain segments.")

        if not isinstance(
            candidate.arrival_assessment,
            WeatherRiskAssessment,
        ):
            raise ValueError(
                "Arrival assessment must be a WeatherRiskAssessment."
            )

        if not isinstance(
            candidate.arrival_assessment.status,
            RiskAssessmentStatus,
        ):
            raise ValueError("Arrival assessment status is invalid.")

        if (
            candidate.arrival_assessment.status
            == RiskAssessmentStatus.UNAVAILABLE
        ):
            if candidate.arrival_assessment.overall_risk is not None:
                raise ValueError(
                    "Unavailable arrival assessments cannot have an overall risk."
                )
        elif not isinstance(
            candidate.arrival_assessment.overall_risk,
            RiskLevel,
        ):
            raise ValueError(
                "Available arrival assessments must have a known overall risk."
            )


def _has_no_travel_hazard(
    candidate: RouteRecommendationCandidate,
) -> bool:
    """Check for known NO_TRAVEL risk, including partial assessments."""

    if candidate.arrival_assessment.overall_risk == RiskLevel.NO_TRAVEL:
        return True

    return any(
        segment.risk_level == RiskLevel.NO_TRAVEL
        for segment in candidate.risk_analysis.segments
    )


def _is_fully_assessed(
    candidate: RouteRecommendationCandidate,
) -> bool:
    """A route is eligible only when every segment and arrival are complete."""

    if (
        candidate.risk_analysis.summary.assessment_status
        != RiskAssessmentStatus.COMPLETE
    ):
        return False

    if candidate.arrival_assessment.status != RiskAssessmentStatus.COMPLETE:
        return False

    return all(
        segment.assessment_status == RiskAssessmentStatus.COMPLETE
        and segment.risk_level is not None
        for segment in candidate.risk_analysis.segments
    )


def _recommendation_sort_key(
    candidate: RouteRecommendationCandidate,
) -> tuple[float, float, float, float]:
    """Apply the agreed route-ranking priorities in order."""

    summary = candidate.risk_analysis.summary

    return (
        summary.severe_miles,
        summary.high_miles,
        summary.average_risk_score,
        candidate.duration_in_seconds,
    )


def recommend_route(
    candidates: Sequence[RouteRecommendationCandidate],
) -> RouteRecommendation:
    """
    Select the safest fully assessed route using the agreed priorities.

    Routes with known NO_TRAVEL hazards are excluded. Routes with incomplete
    weather assessments are not considered eligible for recommendation.
    """

    _validate_candidates(candidates)

    # A route with a known NO_TRAVEL hazard is unsafe, even if its
    # assessment is only partial.
    candidates_with_no_travel = [
        candidate
        for candidate in candidates
        if _has_no_travel_hazard(candidate)
    ]

    # If every alternative has a known NO_TRAVEL hazard, no route is safe.
    if len(candidates_with_no_travel) == len(candidates):
        return RouteRecommendation(
            status=RecommendationStatus.NO_SAFE_ROUTE,
            recommended_route_id=None,
        )

    eligible_candidates = [
        candidate
        for candidate in candidates
        if (
            not _has_no_travel_hazard(candidate)
            and _is_fully_assessed(candidate)
        )
    ]

    if not eligible_candidates:
        return RouteRecommendation(
            status=RecommendationStatus.INSUFFICIENT_DATA,
            recommended_route_id=None,
        )

    recommended_candidate = min(
        eligible_candidates,
        key=_recommendation_sort_key,
    )

    return RouteRecommendation(
        status=RecommendationStatus.RECOMMENDED,
        recommended_route_id=recommended_candidate.route_id,
    )
