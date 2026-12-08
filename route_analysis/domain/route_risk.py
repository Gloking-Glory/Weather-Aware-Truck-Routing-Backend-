import math
from dataclasses import dataclass
from typing import Sequence

from route_analysis.domain.risk import (
    RiskAssessmentStatus,
    RiskLevel,
    WeatherRiskAssessment,
)
from route_analysis.domain.route import RouteCheckpoint
from route_analysis.domain.route_geometry import METERS_PER_MILE


@dataclass(frozen=True)
class RouteRiskSegment:
    """Risk assessment and distance for one section of a route."""

    start_checkpoint_index: int
    end_checkpoint_index: int
    start_distance_miles: float
    end_distance_miles: float
    distance_miles: float
    risk_level: RiskLevel | None
    assessment_status: RiskAssessmentStatus


@dataclass(frozen=True)
class RouteRiskSummary:
    """Mileage totals for fully, partially, and unassessed route sections."""

    low_miles: float
    moderate_miles: float
    high_miles: float
    severe_miles: float
    no_travel_miles: float
    partially_assessed_miles: float
    unavailable_miles: float
    average_risk_score: float | None
    assessment_status: RiskAssessmentStatus


@dataclass(frozen=True)
class RouteRiskAnalysis:
    """Risk segments and their aggregated route-level summary."""

    segments: tuple[RouteRiskSegment, ...]
    summary: RouteRiskSummary


def _validate_inputs(
    checkpoints: Sequence[RouteCheckpoint],
    assessments: Sequence[WeatherRiskAssessment],
) -> None:
    """Validate checkpoint and assessment data before aggregation."""

    if not isinstance(checkpoints, (list, tuple)):
        raise ValueError("Checkpoints must be a list or tuple.")

    if not isinstance(assessments, (list, tuple)):
        raise ValueError("Assessments must be a list or tuple.")

    if len(checkpoints) < 2:
        raise ValueError("At least two checkpoints are required.")

    if len(assessments) != len(checkpoints):
        raise ValueError(
            "There must be exactly one assessment per checkpoint."
        )

    # Validate object types before accessing their attributes.
    for checkpoint in checkpoints:
        if not isinstance(checkpoint, RouteCheckpoint):
            raise ValueError(
                "Every checkpoint must be a RouteCheckpoint instance."
            )

    if checkpoints[0].distance_in_meters != 0:
        raise ValueError("The first checkpoint must start at zero distance.")

    previous_distance = -1.0

    for expected_index, checkpoint in enumerate(checkpoints):
        if checkpoint.checkpoint_index != expected_index:
            raise ValueError(
                "Checkpoint indexes must be consecutive and start at zero."
            )

        distance = checkpoint.distance_in_meters

        if (
            isinstance(distance, bool)
            or not isinstance(distance, (int, float))
            or not math.isfinite(distance)
            or distance < 0
        ):
            raise ValueError(
                "Checkpoint distances must be finite and non-negative."
            )

        if distance <= previous_distance:
            raise ValueError(
                "Checkpoint distances must be strictly increasing."
            )

        previous_distance = distance

    for assessment in assessments:
        if not isinstance(assessment, WeatherRiskAssessment):
            raise ValueError(
                "Every assessment must be a WeatherRiskAssessment instance."
            )

        if not isinstance(assessment.status, RiskAssessmentStatus):
            raise ValueError("Assessment status is invalid.")

        if assessment.status == RiskAssessmentStatus.UNAVAILABLE:
            if assessment.overall_risk is not None:
                raise ValueError(
                    "Unavailable assessments cannot have an overall risk."
                )
        elif not isinstance(assessment.overall_risk, RiskLevel):
            raise ValueError(
                "Available assessments must have a known overall risk."
            )


def _build_segment(
    start: RouteCheckpoint,
    end: RouteCheckpoint,
    assessment: WeatherRiskAssessment,
) -> RouteRiskSegment:
    """Build a segment using the assessment at its starting checkpoint."""

    start_distance_miles = (
        start.distance_in_meters / METERS_PER_MILE
    )
    end_distance_miles = (
        end.distance_in_meters / METERS_PER_MILE
    )

    return RouteRiskSegment(
        start_checkpoint_index=start.checkpoint_index,
        end_checkpoint_index=end.checkpoint_index,
        start_distance_miles=start_distance_miles,
        end_distance_miles=end_distance_miles,
        distance_miles=end_distance_miles - start_distance_miles,
        risk_level=assessment.overall_risk,
        assessment_status=assessment.status,
    )


def _summarize_segments(
    segments: Sequence[RouteRiskSegment],
) -> RouteRiskSummary:
    """Aggregate segment mileage without treating missing data as low risk."""

    mileage_by_risk = {
        RiskLevel.LOW: 0.0,
        RiskLevel.MODERATE: 0.0,
        RiskLevel.HIGH: 0.0,
        RiskLevel.SEVERE: 0.0,
        RiskLevel.NO_TRAVEL: 0.0,
    }

    partially_assessed_miles = 0.0
    unavailable_miles = 0.0
    fully_assessed_miles = 0.0
    weighted_risk_total = 0.0

    for segment in segments:
        distance = segment.distance_miles

        if segment.assessment_status == RiskAssessmentStatus.COMPLETE:
            # Only complete assessments contribute to classified mileage
            # and the average risk score.
            mileage_by_risk[segment.risk_level] += distance
            fully_assessed_miles += distance
            weighted_risk_total += (
                distance * segment.risk_level.severity
            )

        elif segment.assessment_status == RiskAssessmentStatus.PARTIAL:
            partially_assessed_miles += distance

        else:
            unavailable_miles += distance

    if all(
        segment.assessment_status == RiskAssessmentStatus.COMPLETE
        for segment in segments
    ):
        overall_status = RiskAssessmentStatus.COMPLETE
    elif all(
        segment.assessment_status == RiskAssessmentStatus.UNAVAILABLE
        for segment in segments
    ):
        overall_status = RiskAssessmentStatus.UNAVAILABLE
    else:
        overall_status = RiskAssessmentStatus.PARTIAL

    average_risk_score = (
        weighted_risk_total / fully_assessed_miles
        if fully_assessed_miles > 0
        else None
    )

    return RouteRiskSummary(
        low_miles=mileage_by_risk[RiskLevel.LOW],
        moderate_miles=mileage_by_risk[RiskLevel.MODERATE],
        high_miles=mileage_by_risk[RiskLevel.HIGH],
        severe_miles=mileage_by_risk[RiskLevel.SEVERE],
        no_travel_miles=mileage_by_risk[RiskLevel.NO_TRAVEL],
        partially_assessed_miles=partially_assessed_miles,
        unavailable_miles=unavailable_miles,
        average_risk_score=average_risk_score,
        assessment_status=overall_status,
    )


def analyze_route_risk(
    checkpoints: Sequence[RouteCheckpoint],
    assessments: Sequence[WeatherRiskAssessment],
) -> RouteRiskAnalysis:
    """
    Build route segments and calculate mileage-weighted risk totals.

    Each checkpoint assessment applies to the segment starting at that
    checkpoint. The final checkpoint closes the last segment; its own
    assessment is retained for endpoint evaluation but adds no mileage.

    Only COMPLETE assessments contribute to risk-category mileage and
    average risk score. PARTIAL and UNAVAILABLE mileage are tracked
    separately. A partial segment's known risk remains on that segment.
    """

    _validate_inputs(checkpoints, assessments)

    segments = tuple(
        _build_segment(
            start,
            end,
            assessments[index],
        )
        for index, (start, end) in enumerate(
            zip(checkpoints, checkpoints[1:])
        )
    )

    summary = _summarize_segments(segments)

    return RouteRiskAnalysis(
        segments=segments,
        summary=summary,
    )
