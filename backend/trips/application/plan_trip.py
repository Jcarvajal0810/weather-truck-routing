"""Use case: compare three truck routes under the weather each one will meet."""

import logging
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from math import ceil
from time import perf_counter

from trips.domain.corridor import heat_points, snap_points
from trips.domain.forecast import Forecast, hour_floor, hours_after
from trips.domain.geo import MILES_PER_DEGREE_LAT, LatLon
from trips.domain.ranking import Recommendation, RouteSummary, recommend, summarize
from trips.domain.risk import Assessment, Weather, assess
from trips.domain.routes import Checkpoint, Route, overlap, sample_checkpoints

from .ports import (
    NoRouteFound,
    Place,
    ProviderUnavailable,
    RouteQuery,
    RoutingProvider,
    WeatherProvider,
)

logger = logging.getLogger(__name__)

ROUTES_WANTED = 3
SAME_ROUTE_OVERLAP = 0.9
MAX_DETOUR = 1.6
DETOUR_OFFSET = 0.18
"""How far a forced detour is pushed sideways, as a share of the trip length."""

HEATMAP_HOURS = 48
MAX_HEAT_POINTS = 200
MAX_LOCATIONS = 450
"""Open-Meteo's free plan allows 600 calls per minute, and each location counts as one."""


@dataclass(frozen=True, slots=True)
class TripRequest:
    origin: Place
    destination: Place
    departure: datetime
    load_lb: int
    interval_mi: int


@dataclass(frozen=True, slots=True)
class CheckpointReport:
    checkpoint: Checkpoint
    arrival: datetime
    weather: Weather | None
    assessment: Assessment | None


@dataclass(frozen=True, slots=True)
class RouteReport:
    route: Route
    checkpoints: tuple[CheckpointReport, ...]
    summary: RouteSummary


@dataclass(frozen=True, slots=True)
class Heatmap:
    """`hours[h][n]` is the assessment of node `n`, `h` hours after departure."""

    spacing_mi: int
    nodes: tuple[LatLon, ...]
    hours: tuple[tuple[Assessment | None, ...], ...]


@dataclass(frozen=True, slots=True)
class TripPlan:
    request: TripRequest
    routes: tuple[RouteReport, ...]
    recommendation: Recommendation
    heatmap: Heatmap
    weather_resolution_mi: float


class PlanTrip:
    def __init__(self, routing: RoutingProvider, weather: WeatherProvider) -> None:
        self._routing = routing
        self._weather = weather

    def __call__(self, request: TripRequest) -> TripPlan:
        started = perf_counter()
        routes = self._route_options(request)
        routed = perf_counter()
        checkpoints = [sample_checkpoints(route, request.interval_mi) for route in routes]

        spacing_mi, heat = heat_points(routes, request.interval_mi, MAX_HEAT_POINTS)
        stops = [c.point for group in checkpoints for c in group]
        snap_deg, spots = snap_points([*stops, *heat], MAX_LOCATIONS)
        nodes = list(dict.fromkeys(spots[len(stops) :]))
        forecasts = self._forecasts(request, routes, spots)
        logger.info(
            "Plan ready: %d routes in %.1fs, %d weather locations in %.1fs",
            len(routes),
            routed - started,
            len(forecasts),
            perf_counter() - routed,
        )

        reports = []
        remaining = iter(spots)
        for route, group in zip(routes, checkpoints, strict=True):
            rows = tuple(self._inspect(c, forecasts[next(remaining)], request) for c in group)
            stretches = [
                (r.checkpoint.covered_mi, r.assessment.level if r.assessment else None)
                for r in rows
            ]
            reports.append(RouteReport(route, rows, summarize(stretches, route.duration_s)))

        return TripPlan(
            request=request,
            routes=tuple(reports),
            recommendation=recommend([r.summary for r in reports]),
            heatmap=self._heatmap(request, spacing_mi, nodes, forecasts),
            weather_resolution_mi=snap_deg * MILES_PER_DEGREE_LAT,
        )

    # --- routes ---------------------------------------------------------------

    def _route_options(self, request: TripRequest) -> list[Route]:
        query = RouteQuery(
            origin=request.origin.point,
            destination=request.destination.point,
            departure=request.departure,
            load_lb=request.load_lb,
            alternatives=ROUTES_WANTED - 1,
        )
        routes = _distinct([], self._routing.routes(query))
        if not routes:
            raise NoRouteFound("No truck route connects these places.")
        if len(routes) < ROUTES_WANTED:
            routes = _distinct(routes, self._forced_variants(query, routes[0]))
        return routes[:ROUTES_WANTED]

    def _forced_variants(self, query: RouteQuery, fastest: Route) -> list[Route]:
        """The provider may return fewer alternatives than asked: provoke different ones."""
        single = replace(query, alternatives=0)
        variants = [
            replace(single, avoid_tolls=True),
            replace(single, via=_sideways(query, fastest, DETOUR_OFFSET)),
            replace(single, via=_sideways(query, fastest, -DETOUR_OFFSET)),
        ]
        with ThreadPoolExecutor(max_workers=len(variants)) as pool:
            found = [r for group in pool.map(self._try_routes, variants) for r in group]
        limit = fastest.duration_s * MAX_DETOUR
        return sorted((r for r in found if r.duration_s <= limit), key=lambda r: r.duration_s)

    def _try_routes(self, query: RouteQuery) -> list[Route]:
        try:
            return self._routing.routes(query)
        except (NoRouteFound, ProviderUnavailable) as error:
            logger.info("Route variant skipped: %s", error)
            return []

    # --- weather --------------------------------------------------------------

    def _forecasts(
        self, request: TripRequest, routes: Sequence[Route], points: Sequence[LatLon]
    ) -> dict[LatLon, Forecast | None]:
        longest_h = max(r.duration_s for r in routes) / 3600
        # Two spare hours: the start is rounded down, and lookups read the following hour.
        hours = ceil(max(longest_h, HEATMAP_HOURS)) + 3
        unique = list(dict.fromkeys(points))
        found = self._weather.forecasts(unique, hour_floor(request.departure), hours)
        return dict(zip(unique, found, strict=True))

    def _inspect(
        self, checkpoint: Checkpoint, forecast: Forecast | None, request: TripRequest
    ) -> CheckpointReport:
        arrival = request.departure + timedelta(seconds=checkpoint.seconds)
        weather = forecast.at(arrival) if forecast else None
        assessment = assess(weather, request.load_lb) if weather else None
        return CheckpointReport(checkpoint, arrival, weather, assessment)

    def _heatmap(
        self,
        request: TripRequest,
        spacing_mi: int,
        nodes: Sequence[LatLon],
        forecasts: dict[LatLon, Forecast | None],
    ) -> Heatmap:
        def node_at(node: LatLon, moment: datetime) -> Assessment | None:
            forecast = forecasts[node]
            weather = forecast.at(moment) if forecast else None
            return assess(weather, request.load_lb) if weather else None

        moments = [hours_after(request.departure, h) for h in range(HEATMAP_HOURS + 1)]
        return Heatmap(
            spacing_mi, tuple(nodes), tuple(tuple(node_at(n, m) for n in nodes) for m in moments)
        )


def _distinct(accepted: list[Route], candidates: Sequence[Route]) -> list[Route]:
    result = list(accepted)
    for candidate in candidates:
        if all(overlap(candidate, other) < SAME_ROUTE_OVERLAP for other in result):
            result.append(candidate)
    return result


def _sideways(query: RouteQuery, route: Route, offset: float) -> LatLon:
    """A point beside the middle of the route, perpendicular to the straight line."""
    lat, lon = route.point_at(route.distance_mi / 2)
    d_lat = query.destination[0] - query.origin[0]
    d_lon = query.destination[1] - query.origin[1]
    return round(lat + d_lon * offset, 5), round(lon - d_lat * offset, 5)
