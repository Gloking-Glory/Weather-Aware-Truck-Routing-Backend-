import math
from collections.abc import Mapping
from datetime import datetime

from django.utils.dateparse import parse_datetime
from django.utils import timezone
from rest_framework import serializers

# pylint: disable=abstract-method
class StrictSerializer(serializers.Serializer):
    """Reject fields that are not explicitly declared."""

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            unknown_fields = set(data.keys()) - set(self.fields.keys())

            if unknown_fields:
                raise serializers.ValidationError(
                    {
                        field: ["Unknown field."]
                        for field in sorted(unknown_fields)
                    }
                )

        return super().to_internal_value(data)


class TimezoneAwareDateTimeField(serializers.DateTimeField):
    default_error_messages = {
        "naive": (
            "Datetime must include timezone information, "
            "such as Z or +01:00."
        ),
    }

    def to_internal_value(self, value):
        if isinstance(value, str):
            try:
                parsed_value = parse_datetime(value)
            except ValueError:
                parsed_value = None

            if parsed_value is not None and timezone.is_naive(parsed_value):
                self.fail("naive")

        elif isinstance(value, datetime) and timezone.is_naive(value):
            self.fail("naive")

        return super().to_internal_value(value)


class LocationInputSerializer(StrictSerializer):
    name = serializers.CharField(max_length=120)

    latitude = serializers.FloatField(
        min_value=-90,
        max_value=90,
    )

    longitude = serializers.FloatField(
        min_value=-180,
        max_value=180,
    )

    def validate_latitude(self, value):
        if not math.isfinite(value):
            raise serializers.ValidationError(
                "Latitude must be a finite number."
            )

        return value

    def validate_longitude(self, value):
        if not math.isfinite(value):
            raise serializers.ValidationError(
                "Longitude must be a finite number."
            )

        return value


class RouteAnalysisRequestSerializer(StrictSerializer):
    origin = LocationInputSerializer()
    destination = LocationInputSerializer()

    departure_time = TimezoneAwareDateTimeField(
        input_formats=["iso-8601"],
    )

    load_weight_lbs = serializers.IntegerField(min_value=1)

    sampling_interval_miles = serializers.IntegerField()

    def validate_sampling_interval_miles(self, value):
        allowed_intervals = {10, 25, 50}

        if value not in allowed_intervals:
            raise serializers.ValidationError(
                "Sampling interval must be 10, 25, or 50 miles."
            )

        return value

    def validate(self, attrs):
        origin = attrs["origin"]
        destination = attrs["destination"]

        same_coordinates = (
            origin["latitude"] == destination["latitude"]
            and origin["longitude"] == destination["longitude"]
        )

        if same_coordinates:
            raise serializers.ValidationError(
                {
                    "destination": (
                        "Origin and destination must have different coordinates."
                    )
                }
            )

        return attrs