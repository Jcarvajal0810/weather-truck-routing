"""Input validation. Unknown fields are rejected, so typos never pass in silence."""

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from rest_framework import serializers
from tzfpy import get_tz

from trips.application.plan_trip import TripRequest
from trips.application.ports import Place
from trips.domain.geo import distance_mi

INTERVALS_MI = (10, 25, 50)
MAX_LOAD_LB = 80_000
MAX_DAYS_AHEAD = 14
LATE_TOLERANCE = timedelta(minutes=30)


class StrictSerializer(serializers.Serializer[Any]):
    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, dict) and (unknown := set(data) - set(self.fields)):
            raise serializers.ValidationError(
                {name: ["Unknown field."] for name in sorted(map(str, unknown))}
            )
        return super().to_internal_value(data)


class PlaceSerializer(StrictSerializer):
    label = serializers.CharField(max_length=200)  # type: ignore[assignment]
    lat = serializers.FloatField(min_value=-85, max_value=85)
    lon = serializers.FloatField(min_value=-180, max_value=180)


class PlacesQuerySerializer(serializers.Serializer[Any]):
    q = serializers.CharField(min_length=2, max_length=120)


class PlanTripSerializer(StrictSerializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departureLocal = serializers.RegexField(
        r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$",
        help_text="Wall-clock time at the origin, YYYY-MM-DDTHH:MM.",
    )
    loadLb = serializers.IntegerField(min_value=1, max_value=MAX_LOAD_LB)
    intervalMi = serializers.ChoiceField(choices=INTERVALS_MI)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        origin, destination = _place(attrs["origin"]), _place(attrs["destination"])
        if distance_mi(origin.point, destination.point) < 1:
            raise serializers.ValidationError(
                {"destination": ["Pick a destination at least one mile away."]}
            )
        attrs["trip"] = TripRequest(
            origin=origin,
            destination=destination,
            departure=_departure(attrs["departureLocal"], origin),
            load_lb=attrs["loadLb"],
            interval_mi=attrs["intervalMi"],
        )
        return attrs


def _place(data: dict[str, Any]) -> Place:
    return Place(data["label"], (data["lat"], data["lon"]))


def timezone_at(lat: float, lon: float) -> str:
    return get_tz(lon, lat) or "UTC"


def _departure(text: str, origin: Place) -> datetime:
    try:
        local = datetime.fromisoformat(text)
    except ValueError:
        raise serializers.ValidationError({"departureLocal": ["This date is not valid."]}) from None
    moment = local.replace(tzinfo=ZoneInfo(timezone_at(*origin.point))).astimezone(UTC)
    now = datetime.now(UTC)
    if moment < now - LATE_TOLERANCE:
        raise serializers.ValidationError(
            {"departureLocal": ["This time has already passed at the origin."]}
        )
    if moment > now + timedelta(days=MAX_DAYS_AHEAD):
        raise serializers.ValidationError(
            {"departureLocal": [f"Forecasts only reach {MAX_DAYS_AHEAD} days ahead."]}
        )
    return max(moment, now.replace(second=0, microsecond=0))
