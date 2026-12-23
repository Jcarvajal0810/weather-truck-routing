"""Turns a TripPlan into the JSON contract the map consumes."""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from itertools import groupby
from typing import Any

from trips.application.plan_trip import CheckpointReport, Heatmap, RouteReport, TripPlan
from trips.application.ports import Place
from trips.domain.risk import Assessment, RiskLevel

from .serializers import timezone_at

UNKNOWN = "UNKNOWN"
NO_DATA = -1


def present_plan(plan: TripPlan, demo: bool) -> dict[str, Any]:
    request, recommendation = plan.request, plan.recommendation
    rank = {index: position + 1 for position, index in enumerate(recommendation.order)}
    routes = [_route(r, f"route-{i + 1}", rank[i]) for i, r in enumerate(plan.routes)]
    return {
        "demo": demo,
        "trip": {
            "origin": present_place(request.origin),
            "destination": present_place(request.destination),
            "departure": _iso(request.departure),
            "originTimezone": timezone_at(*request.origin.point),
            "loadLb": request.load_lb,
            "intervalMi": request.interval_mi,
            "weatherResolutionMi": round(plan.weather_resolution_mi, 1),
        },
        "recommendation": {
            "verdict": recommendation.verdict.value,
            "routeId": f"route-{recommendation.order[0] + 1}",
            "reason": recommendation.reason,
        },
        "routes": sorted(routes, key=lambda r: r["rank"]),
        "heatmap": _heatmap(plan.heatmap),
    }


def present_place(place: Place) -> dict[str, Any]:
    return {"label": place.label, "lat": place.point[0], "lon": place.point[1]}


def _route(report: RouteReport, route_id: str, rank: int) -> dict[str, Any]:
    summary = report.summary
    path, segments = _path(report)
    return {
        "id": route_id,
        "rank": rank,
        "via": report.route.via,
        "distanceMi": round(report.route.distance_mi, 1),
        "durationMin": round(report.route.duration_s / 60),
        "arrival": _iso(report.checkpoints[-1].arrival),
        "arrivalTimezone": timezone_at(*report.checkpoints[-1].checkpoint.point),
        "averageRisk": None if summary.average_risk is None else round(summary.average_risk, 2),
        "worstLevel": _worst(report.checkpoints),
        "milesByLevel": {
            **{level.name: round(mi, 1) for level, mi in summary.miles_by_level.items()},
            UNKNOWN: round(summary.unknown_mi, 1),
        },
        "path": path,
        "segments": segments,
        "checkpoints": [_checkpoint(c) for c in report.checkpoints],
    }


def _path(report: RouteReport) -> tuple[list[list[float]], list[dict[str, Any]]]:
    """One polyline of [lon, lat, minutes], plus index ranges that share a risk level."""
    path: list[list[float]] = []
    segments: list[dict[str, Any]] = []
    for level, group in groupby(report.checkpoints, key=_level):
        stretch = list(group)
        start, end = stretch[0].checkpoint.start_mi, stretch[-1].checkpoint.end_mi
        vertices = [
            [round(lon, 5), round(lat, 5), round(seconds / 60, 1)]
            for lat, lon, seconds in report.route.slice(start, end)
        ]
        first = max(len(path) - 1, 0)
        path += vertices[1:] if path else vertices
        segments.append(
            {
                "level": level,
                "from": first,
                "to": len(path) - 1,
                "startMi": round(start, 1),
                "endMi": round(end, 1),
            }
        )
    return path, segments


def _checkpoint(report: CheckpointReport) -> dict[str, Any]:
    checkpoint, weather, assessment = report.checkpoint, report.weather, report.assessment
    return {
        "mile": round(checkpoint.mile, 1),
        "lat": round(checkpoint.point[0], 5),
        "lon": round(checkpoint.point[1], 5),
        "eta": _iso(report.arrival),
        "timezone": timezone_at(*checkpoint.point),
        "level": _level(report),
        "reason": assessment.reason if assessment else "No forecast for this place and time",
        "raisedByLoad": assessment.raised_by_load if assessment else False,
        "weather": weather
        and {
            "windMph": round(weather.wind_mph, 1),
            "gustMph": None if weather.gust_mph is None else round(weather.gust_mph, 1),
            "rainInHr": round(weather.rain_in_hr, 2),
            "snowInHr": round(weather.snow_in_hr, 2),
        },
    }


def _heatmap(heatmap: Heatmap) -> dict[str, Any]:
    """Intensities x10 as integers (0-50, -1 = no data): `layers[name][hour][node]`."""

    def layer(read: Callable[[Assessment], float]) -> list[list[int]]:
        return [[NO_DATA if a is None else int(read(a) * 10) for a in row] for row in heatmap.hours]

    return {
        "spacingMi": heatmap.spacing_mi,
        "nodes": [[lon, lat] for lat, lon in heatmap.nodes],
        "layers": {
            "risk": layer(lambda a: a.intensity),
            "wind": layer(lambda a: a.wind.intensity),
            "rain": layer(lambda a: a.rain.intensity),
            "snow": layer(lambda a: a.snow.intensity),
        },
    }


def _level(report: CheckpointReport) -> str:
    return report.assessment.level.name if report.assessment else UNKNOWN


def _worst(reports: Sequence[CheckpointReport]) -> str:
    levels: list[RiskLevel] = [r.assessment.level for r in reports if r.assessment]
    return max(levels).name if levels else UNKNOWN


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
