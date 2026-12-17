from __future__ import annotations

from datetime import datetime, timedelta, timezone

from django.utils import timezone as dj_tz
from rest_framework import serializers

from .services import VALID_INTERVALS, LocationInput, TripRequest


class LocationField(serializers.Field):
    """Accepts "Dallas, TX" or {"label": ..., "lat": ..., "lng": ...}."""

    default_error_messages = {"invalid": "Enter a valid location.", "blank": "Enter a location."}

    def to_internal_value(self, data):
        if isinstance(data, str):
            label = data.strip()
            if len(label) < 2:
                self.fail("blank")
            return LocationInput(label)
        if isinstance(data, dict):
            label = str(data.get("label") or "").strip()
            try:
                lat, lng = float(data["lat"]), float(data["lng"])
            except (KeyError, TypeError, ValueError):
                lat = lng = None
            if lat is None or lng is None:
                if len(label) < 2:
                    self.fail("blank")
                return LocationInput(label)
            if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                self.fail("invalid")
            return LocationInput(label or f"{lat:.4f}, {lng:.4f}", lat, lng)
        self.fail("invalid")

    def to_representation(self, value):
        return value.label


class TripRequestSerializer(serializers.Serializer):
    origin = LocationField()
    destination = LocationField()
    departure_datetime = serializers.DateTimeField()
    load_weight_lb = serializers.FloatField()
    checkpoint_interval_miles = serializers.IntegerField()

    def validate_departure_datetime(self, value):
        if dj_tz.is_naive(value):
            value = value.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        if value < now - timedelta(hours=24):
            raise serializers.ValidationError("Departure can't be more than 24 hours in the past.")
        if value > now + timedelta(days=13):
            raise serializers.ValidationError("Forecasts are only available up to about 14 days ahead.")
        return value

    def validate_load_weight_lb(self, value):
        if value <= 0:
            raise serializers.ValidationError("Load weight must be greater than zero.")
        if value > 200_000:
            raise serializers.ValidationError("Load weight looks too high. Enter pounds (lb), up to 200,000.")
        return value

    def validate_checkpoint_interval_miles(self, value):
        if value not in VALID_INTERVALS:
            raise serializers.ValidationError("Choose 10, 25 or 50 miles.")
        return value

    def to_request(self) -> TripRequest:
        d = self.validated_data
        return TripRequest(d["origin"], d["destination"], d["departure_datetime"],
                           d["load_weight_lb"], d["checkpoint_interval_miles"])
