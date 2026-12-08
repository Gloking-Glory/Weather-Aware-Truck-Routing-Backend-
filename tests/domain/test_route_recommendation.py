from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from route_analysis.domain.risk import (
    RiskAssessmentStatus,
    RiskLevel,
    WeatherRiskAssessment,
)
from route_analysis.domain.route import RouteCheckpoint
from route_analysis.domain.route_geometry import METERS_PER_MILE
from route_analysis.domain.route_recommendation import (
    RecommendationStatus,
    RouteRecommendationCandidate,
    recommend_route,
)
from route_analysis.domain.route_risk import analyze_route_risk


DEPARTURE_TIME = datetime(
    2026, 12, 10, 8, 0, tzinfo=timezone.utc
)


def make_checkpoints(distance_miles=25):
    return (
        RouteCheckpoint(
            checkpoint_index=0,
            distance_in_meters=0,
            latitude=6.5,
            longitude=3.3,
            travel_time_in_seconds=0,
            estimated_arrival_time=DEPARTURE_TIME,
        ),
        RouteCheckpoint(
            checkpoint_index=1,
            distance_in_meters=distance_miles * METERS_PER_MILE,
            latitude=6.7,
            longitude=3.5,
            travel_time_in_seconds=3600,
            estimated_arrival_time=DEPARTURE_TIME + timedelta(hours=1),
        ),
    )


def make_assessment(
    risk_level=RiskLevel.LOW,
    status=RiskAssessmentStatus.COMPLETE,
):
    return WeatherRiskAssessment(
        wind_risk=risk_level,
        rain_risk=risk_level,
        snow_risk=risk_level,
        overall_risk=risk_level,
        status=status,
    )


def make_candidate(
    route_id,
    segment_risk=RiskLevel.LOW,
    duration_in_seconds=3600,
    arrival_risk=RiskLevel.LOW,
    segment_status=RiskAssessmentStatus.COMPLETE,
    arrival_status=RiskAssessmentStatus.COMPLETE,
    distance_miles=25,
):
    checkpoints = make_checkpoints(distance_miles)

    segment_assessment = make_assessment(
        segment_risk,
        segment_status,
    )

    destination_assessment = make_assessment(
        arrival_risk,
        arrival_status,
    )

    risk_analysis = analyze_route_risk(
        checkpoints,
        [
            segment_assessment,
            destination_assessment,
        ],
    )

    return RouteRecommendationCandidate(
        route_id=route_id,
        duration_in_seconds=duration_in_seconds,
        risk_analysis=risk_analysis,
        arrival_assessment=destination_assessment,
    )


def update_candidate_summary(candidate, **changes):
    """Update summary metrics without changing the route's segments."""

    updated_summary = replace(
        candidate.risk_analysis.summary,
        **changes,
    )

    updated_analysis = replace(
        candidate.risk_analysis,
        summary=updated_summary,
    )

    return replace(
        candidate,
        risk_analysis=updated_analysis,
    )


# ---------------------------------------------------------------------------
# Route ranking priorities
# ---------------------------------------------------------------------------


def test_recommends_route_with_fewest_severe_miles():
    candidates = [
        make_candidate(
            "route-a",
            segment_risk=RiskLevel.SEVERE,
            distance_miles=25,
        ),
        make_candidate(
            "route-b",
            segment_risk=RiskLevel.HIGH,
            distance_miles=25,
        ),
    ]

    result = recommend_route(candidates)

    assert result.status == RecommendationStatus.RECOMMENDED
    assert result.recommended_route_id == "route-b"


def test_uses_high_miles_when_severe_miles_are_equal():
    route_a = update_candidate_summary(
        make_candidate("route-a"),
        severe_miles=0,
        high_miles=10,
        average_risk_score=0.5,
    )

    route_b = update_candidate_summary(
        make_candidate("route-b"),
        severe_miles=0,
        high_miles=5,
        average_risk_score=1.5,
    )

    result = recommend_route([route_a, route_b])

    # Severe miles tie. Route B wins on fewer High miles,
    # even though its average risk score is higher.
    assert result.recommended_route_id == "route-b"


def test_uses_average_risk_score_after_severe_and_high_miles():
    route_a = update_candidate_summary(
        make_candidate("route-a"),
        severe_miles=0,
        high_miles=0,
        average_risk_score=1.0,
    )

    route_b = update_candidate_summary(
        make_candidate("route-b"),
        severe_miles=0,
        high_miles=0,
        average_risk_score=0.5,
    )

    result = recommend_route([route_a, route_b])

    assert result.recommended_route_id == "route-b"


def test_uses_shorter_duration_as_final_tiebreaker():
    candidates = [
        make_candidate("route-a", duration_in_seconds=4000),
        make_candidate("route-b", duration_in_seconds=3000),
    ]

    result = recommend_route(candidates)

    assert result.recommended_route_id == "route-b"


# ---------------------------------------------------------------------------
# NO_TRAVEL safety restrictions
# ---------------------------------------------------------------------------


def test_excludes_route_with_complete_no_travel_segment():
    candidates = [
        make_candidate(
            "route-a",
            segment_risk=RiskLevel.NO_TRAVEL,
        ),
        make_candidate(
            "route-b",
            segment_risk=RiskLevel.LOW,
        ),
    ]

    result = recommend_route(candidates)

    assert result.status == RecommendationStatus.RECOMMENDED
    assert result.recommended_route_id == "route-b"


def test_excludes_route_with_partial_known_no_travel_segment():
    candidates = [
        make_candidate(
            "route-a",
            segment_risk=RiskLevel.NO_TRAVEL,
            segment_status=RiskAssessmentStatus.PARTIAL,
        ),
        make_candidate(
            "route-b",
            segment_risk=RiskLevel.LOW,
        ),
    ]

    result = recommend_route(candidates)

    assert result.status == RecommendationStatus.RECOMMENDED
    assert result.recommended_route_id == "route-b"


def test_excludes_route_with_no_travel_arrival_assessment():
    candidates = [
        make_candidate(
            "route-a",
            arrival_risk=RiskLevel.NO_TRAVEL,
        ),
        make_candidate(
            "route-b",
            arrival_risk=RiskLevel.LOW,
        ),
    ]

    result = recommend_route(candidates)

    assert result.status == RecommendationStatus.RECOMMENDED
    assert result.recommended_route_id == "route-b"


def test_returns_no_safe_route_when_every_route_has_no_travel_hazard():
    candidates = [
        make_candidate(
            "route-a",
            segment_risk=RiskLevel.NO_TRAVEL,
        ),
        make_candidate(
            "route-b",
            arrival_risk=RiskLevel.NO_TRAVEL,
        ),
    ]

    result = recommend_route(candidates)

    assert result.status == RecommendationStatus.NO_SAFE_ROUTE
    assert result.recommended_route_id is None


# ---------------------------------------------------------------------------
# Incomplete and unavailable weather data
# ---------------------------------------------------------------------------


def test_partial_route_is_not_recommended_as_safe():
    candidates = [
        make_candidate(
            "route-a",
            segment_risk=RiskLevel.LOW,
            segment_status=RiskAssessmentStatus.PARTIAL,
        ),
    ]

    result = recommend_route(candidates)

    assert result.status == RecommendationStatus.INSUFFICIENT_DATA
    assert result.recommended_route_id is None


def test_unavailable_route_is_not_recommended_as_safe():
    candidates = [
        make_candidate(
            "route-a",
            segment_risk=None,
            segment_status=RiskAssessmentStatus.UNAVAILABLE,
        ),
    ]

    result = recommend_route(candidates)

    assert result.status == RecommendationStatus.INSUFFICIENT_DATA
    assert result.recommended_route_id is None


def test_incomplete_arrival_assessment_prevents_recommendation():
    candidates = [
        make_candidate(
            "route-a",
            arrival_risk=RiskLevel.LOW,
            arrival_status=RiskAssessmentStatus.PARTIAL,
        ),
    ]

    result = recommend_route(candidates)

    assert result.status == RecommendationStatus.INSUFFICIENT_DATA
    assert result.recommended_route_id is None


def test_incomplete_route_does_not_block_fully_assessed_safe_route():
    candidates = [
        make_candidate(
            "route-a",
            segment_risk=RiskLevel.LOW,
            segment_status=RiskAssessmentStatus.PARTIAL,
        ),
        make_candidate(
            "route-b",
            segment_risk=RiskLevel.MODERATE,
        ),
    ]

    result = recommend_route(candidates)

    assert result.status == RecommendationStatus.RECOMMENDED
    assert result.recommended_route_id == "route-b"


def test_no_travel_and_incomplete_alternative_returns_insufficient_data():
    candidates = [
        make_candidate(
            "route-a",
            segment_risk=RiskLevel.NO_TRAVEL,
        ),
        make_candidate(
            "route-b",
            segment_risk=RiskLevel.LOW,
            segment_status=RiskAssessmentStatus.PARTIAL,
        ),
    ]

    result = recommend_route(candidates)

    # We cannot establish that every alternative is unsafe because
    # route B has incomplete weather data.
    assert result.status == RecommendationStatus.INSUFFICIENT_DATA
    assert result.recommended_route_id is None


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------


def test_rejects_empty_candidate_list():
    with pytest.raises(ValueError, match="At least one"):
        recommend_route([])


def test_rejects_non_candidate_items():
    with pytest.raises(ValueError, match="RouteRecommendationCandidate"):
        recommend_route([object()])


def test_rejects_duplicate_route_ids():
    candidates = [
        make_candidate("route-a"),
        make_candidate("route-a"),
    ]

    with pytest.raises(ValueError, match="unique"):
        recommend_route(candidates)


@pytest.mark.parametrize(
    "duration",
    [0, -1, float("inf"), float("nan"), True],
)
def test_rejects_invalid_route_duration(duration):
    candidate = make_candidate(
        "route-a",
        duration_in_seconds=duration,
    )

    with pytest.raises(ValueError, match="duration"):
        recommend_route([candidate])
