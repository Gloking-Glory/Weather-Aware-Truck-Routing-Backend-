from datetime import datetime, timedelta, timezone

import pytest

from route_analysis.domain.risk import (
    RiskAssessmentStatus,
    RiskLevel,
    WeatherRiskAssessment,
)
from route_analysis.domain.route import RouteCheckpoint
from route_analysis.domain.route_geometry import METERS_PER_MILE
from route_analysis.domain.route_risk import analyze_route_risk


DEPARTURE_TIME = datetime(
    2026, 12, 10, 8, 0, tzinfo=timezone.utc
)


def make_checkpoints(distances_miles):
    return tuple(
        RouteCheckpoint(
            checkpoint_index=index,
            distance_in_meters=distance * METERS_PER_MILE,
            latitude=6.5 + index * 0.1,
            longitude=3.3 + index * 0.1,
            travel_time_in_seconds=index * 600,
            estimated_arrival_time=(
                DEPARTURE_TIME + timedelta(seconds=index * 600)
            ),
        )
        for index, distance in enumerate(distances_miles)
    )


def make_assessment(
    risk_level=None,
    status=RiskAssessmentStatus.COMPLETE,
):
    return WeatherRiskAssessment(
        wind_risk=risk_level,
        rain_risk=risk_level,
        snow_risk=risk_level,
        overall_risk=risk_level,
        status=status,
    )


def test_builds_segments_between_consecutive_checkpoints():
    checkpoints = make_checkpoints([0, 25, 50, 60])
    assessments = [
        make_assessment(RiskLevel.LOW),
        make_assessment(RiskLevel.MODERATE),
        make_assessment(RiskLevel.HIGH),
        make_assessment(RiskLevel.SEVERE),
    ]

    result = analyze_route_risk(checkpoints, assessments)

    assert len(result.segments) == 3

    assert [
        segment.distance_miles
        for segment in result.segments
    ] == pytest.approx([25, 25, 10])

    assert [
        segment.risk_level
        for segment in result.segments
    ] == [
        RiskLevel.LOW,
        RiskLevel.MODERATE,
        RiskLevel.HIGH,
    ]


def test_uses_starting_checkpoint_assessment_for_each_segment():
    checkpoints = make_checkpoints([0, 25, 50])
    assessments = [
        make_assessment(RiskLevel.HIGH),
        make_assessment(RiskLevel.LOW),
        make_assessment(RiskLevel.SEVERE),
    ]

    result = analyze_route_risk(checkpoints, assessments)

    assert result.segments[0].risk_level == RiskLevel.HIGH
    assert result.segments[1].risk_level == RiskLevel.LOW

    # The destination assessment does not create another segment.
    assert len(result.segments) == 2


def test_includes_final_partial_segment_distance():
    checkpoints = make_checkpoints([0, 25, 50, 63.5])
    assessments = [
        make_assessment(RiskLevel.LOW),
        make_assessment(RiskLevel.MODERATE),
        make_assessment(RiskLevel.SEVERE),
        make_assessment(RiskLevel.HIGH),
    ]

    result = analyze_route_risk(checkpoints, assessments)

    assert result.segments[-1].distance_miles == pytest.approx(13.5)
    assert sum(
        segment.distance_miles for segment in result.segments
    ) == pytest.approx(63.5)


def test_calculates_complete_risk_mileage():
    checkpoints = make_checkpoints([0, 10, 30, 40, 50])
    assessments = [
        make_assessment(RiskLevel.LOW),
        make_assessment(RiskLevel.MODERATE),
        make_assessment(RiskLevel.HIGH),
        make_assessment(RiskLevel.SEVERE),
        make_assessment(RiskLevel.NO_TRAVEL),
    ]

    result = analyze_route_risk(checkpoints, assessments)
    summary = result.summary

    assert summary.low_miles == pytest.approx(10)
    assert summary.moderate_miles == pytest.approx(20)
    assert summary.high_miles == pytest.approx(10)
    assert summary.severe_miles == pytest.approx(10)
    assert summary.no_travel_miles == pytest.approx(0)


def test_calculates_distance_weighted_average_risk_score():
    checkpoints = make_checkpoints([0, 10, 30])
    assessments = [
        make_assessment(RiskLevel.LOW),
        make_assessment(RiskLevel.SEVERE),
        make_assessment(RiskLevel.HIGH),
    ]

    result = analyze_route_risk(checkpoints, assessments)

    # (10 * 0 + 20 * 3) / 30 = 2
    assert result.summary.average_risk_score == pytest.approx(2.0)


def test_partial_mileage_is_separate_from_classified_mileage():
    checkpoints = make_checkpoints([0, 10, 20, 30])
    assessments = [
        make_assessment(RiskLevel.LOW),
        make_assessment(
            RiskLevel.HIGH,
            RiskAssessmentStatus.PARTIAL,
        ),
        make_assessment(
            None,
            RiskAssessmentStatus.UNAVAILABLE,
        ),
        make_assessment(RiskLevel.LOW),
    ]

    result = analyze_route_risk(checkpoints, assessments)
    summary = result.summary

    assert summary.low_miles == pytest.approx(10)
    assert summary.high_miles == pytest.approx(0)
    assert summary.partially_assessed_miles == pytest.approx(10)
    assert summary.unavailable_miles == pytest.approx(10)

    # The partial segment still retains its known risk.
    assert result.segments[1].risk_level == RiskLevel.HIGH
    assert (
        result.segments[1].assessment_status
        == RiskAssessmentStatus.PARTIAL
    )


def test_unavailable_weather_is_not_classified_as_low_risk():
    checkpoints = make_checkpoints([0, 25])
    assessments = [
        make_assessment(
            None,
            RiskAssessmentStatus.UNAVAILABLE,
        ),
        make_assessment(
            None,
            RiskAssessmentStatus.UNAVAILABLE,
        ),
    ]

    result = analyze_route_risk(checkpoints, assessments)
    summary = result.summary

    assert summary.low_miles == 0
    assert summary.moderate_miles == 0
    assert summary.high_miles == 0
    assert summary.severe_miles == 0
    assert summary.no_travel_miles == 0
    assert summary.unavailable_miles == pytest.approx(25)
    assert summary.average_risk_score is None
    assert summary.assessment_status == RiskAssessmentStatus.UNAVAILABLE


def test_partial_known_no_travel_risk_is_preserved_on_segment():
    checkpoints = make_checkpoints([0, 25])
    assessments = [
        make_assessment(
            RiskLevel.NO_TRAVEL,
            RiskAssessmentStatus.PARTIAL,
        ),
        make_assessment(
            None,
            RiskAssessmentStatus.UNAVAILABLE,
        ),
    ]

    result = analyze_route_risk(checkpoints, assessments)

    assert result.segments[0].risk_level == RiskLevel.NO_TRAVEL
    assert (
        result.segments[0].assessment_status
        == RiskAssessmentStatus.PARTIAL
    )
    assert result.summary.partially_assessed_miles == pytest.approx(25)
    assert result.summary.no_travel_miles == 0


def test_complete_route_has_complete_summary_status():
    checkpoints = make_checkpoints([0, 10, 20])
    assessments = [
        make_assessment(RiskLevel.LOW),
        make_assessment(RiskLevel.HIGH),
        make_assessment(RiskLevel.MODERATE),
    ]

    result = analyze_route_risk(checkpoints, assessments)

    assert result.summary.assessment_status == RiskAssessmentStatus.COMPLETE


def test_mixed_assessment_statuses_produce_partial_route_status():
    checkpoints = make_checkpoints([0, 10, 20])
    assessments = [
        make_assessment(RiskLevel.LOW),
        make_assessment(
            None,
            RiskAssessmentStatus.UNAVAILABLE,
        ),
        make_assessment(RiskLevel.HIGH),
    ]

    result = analyze_route_risk(checkpoints, assessments)

    assert result.summary.assessment_status == RiskAssessmentStatus.PARTIAL


def test_rejects_fewer_than_two_checkpoints():
    with pytest.raises(ValueError, match="At least two checkpoints"):
        analyze_route_risk(
            make_checkpoints([0]),
            [make_assessment(RiskLevel.LOW)],
        )


def test_rejects_mismatched_assessment_count():
    with pytest.raises(ValueError, match="exactly one assessment"):
        analyze_route_risk(
            make_checkpoints([0, 10, 20]),
            [make_assessment(RiskLevel.LOW)],
        )


@pytest.mark.parametrize(
    "distances",
    [
        [0, 0],
        [0, 20, 10],
        [0, -10],
    ],
)
def test_rejects_invalid_checkpoint_distances(distances):
    checkpoints = make_checkpoints(distances)
    assessments = [
        make_assessment(RiskLevel.LOW)
        for _ in checkpoints
    ]

    with pytest.raises(ValueError):
        analyze_route_risk(checkpoints, assessments)


def test_rejects_non_checkpoint_items():
    with pytest.raises(ValueError, match="RouteCheckpoint"):
        analyze_route_risk(
            [object(), object()],
            [
                make_assessment(RiskLevel.LOW),
                make_assessment(RiskLevel.LOW),
            ],
        )


def test_rejects_non_assessment_items():
    with pytest.raises(ValueError, match="WeatherRiskAssessment"):
        analyze_route_risk(
            make_checkpoints([0, 10]),
            [object(), make_assessment(RiskLevel.LOW)],
        )


def test_rejects_unavailable_assessment_with_overall_risk():
    invalid_assessment = make_assessment(
        RiskLevel.LOW,
        RiskAssessmentStatus.UNAVAILABLE,
    )

    with pytest.raises(ValueError, match="cannot have an overall risk"):
        analyze_route_risk(
            make_checkpoints([0, 10]),
            [invalid_assessment, make_assessment(RiskLevel.LOW)],
        )


def test_rejects_available_assessment_without_overall_risk():
    invalid_assessment = make_assessment(
        None,
        RiskAssessmentStatus.COMPLETE,
    )

    with pytest.raises(ValueError, match="known overall risk"):
        analyze_route_risk(
            make_checkpoints([0, 10]),
            [invalid_assessment, make_assessment(RiskLevel.LOW)],
        )

def test_rejects_route_that_does_not_start_at_zero():
    checkpoints = make_checkpoints([5, 15])
    assessments = [
        make_assessment(RiskLevel.LOW),
        make_assessment(RiskLevel.HIGH),
    ]

    with pytest.raises(ValueError, match="start at zero"):
        analyze_route_risk(checkpoints, assessments)


def test_rejects_non_consecutive_checkpoint_indexes():
    checkpoints = list(make_checkpoints([0, 10]))
    checkpoints[1] = RouteCheckpoint(
        checkpoint_index=5,
        distance_in_meters=10 * METERS_PER_MILE,
        latitude=6.6,
        longitude=3.4,
        travel_time_in_seconds=600,
        estimated_arrival_time=DEPARTURE_TIME + timedelta(minutes=10),
    )

    with pytest.raises(ValueError, match="consecutive"):
        analyze_route_risk(
            checkpoints,
            [
                make_assessment(RiskLevel.LOW),
                make_assessment(RiskLevel.HIGH),
            ],
        )