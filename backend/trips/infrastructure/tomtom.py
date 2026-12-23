"""TomTom truck routing and place search."""

from datetime import UTC, datetime, timedelta
from itertools import accumulate, pairwise
from typing import Any
from urllib.parse import quote

import httpx

from trips.application.ports import NoRouteFound, Place, ProviderUnavailable, RouteQuery
from trips.domain.geo import METERS_PER_MILE, LatLon, distance_mi
from trips.domain.routes import Route
from trips.infrastructure.http_client import ProviderResponseError, get_json

PROVIDER = "TomTom"
ROUTING_URL = "https://api.tomtom.com/routing/1/calculateRoute"
SEARCH_URL = "https://api.tomtom.com/search/2/search"
EMPTY_TRUCK_LB = 35_000
KG_PER_LB = 0.45359237
NO_ROUTE_MESSAGES = {
    "NO_ROUTE_FOUND": "No truck route connects those places.",
    "MAP_MATCHING_FAILURE": "One of the places is not near a road a truck can use.",
}
_MALFORMED = (KeyError, TypeError, ValueError, IndexError, AttributeError)


class TomTom:
    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        self._key = api_key
        self._client = client or httpx.Client(timeout=httpx.Timeout(25.0, connect=5.0))

    def routes(self, query: RouteQuery) -> list[Route]:
        stops = [query.origin, *([query.via] if query.via else []), query.destination]
        path = ":".join(f"{lat:.6f},{lon:.6f}" for lat, lon in stops)
        data = self._get(f"{ROUTING_URL}/{path}/json", self._route_params(query))
        try:
            routes = [_route(raw) for raw in data["routes"]]
        except _MALFORMED:
            raise ProviderUnavailable(PROVIDER, "unexpected response") from None
        if not routes:
            raise NoRouteFound(NO_ROUTE_MESSAGES["NO_ROUTE_FOUND"])
        return routes

    def search(self, text: str, limit: int = 5) -> list[Place]:
        data = self._get(
            f"{SEARCH_URL}/{quote(text, safe='')}.json",
            {
                "key": self._key,
                "typeahead": "true",
                "limit": limit,
                "countrySet": "US,CA,MX",
                "language": "en-US",
            },
        )
        try:
            results = list(data["results"])
        except _MALFORMED:
            raise ProviderUnavailable(PROVIDER, "unexpected response") from None
        places: dict[str, Place] = {}
        for result in results:
            if place := _place(result):
                places.setdefault(place.label, place)
        return list(places.values())

    def _route_params(self, query: RouteQuery) -> dict[str, Any]:
        params: dict[str, Any] = {
            "key": self._key,
            "travelMode": "truck",
            "vehicleCommercial": "true",
            "vehicleWeight": round((query.load_lb + EMPTY_TRUCK_LB) * KG_PER_LB),
            "vehicleHeight": 4.11,
            "vehicleWidth": 2.6,
            "vehicleLength": 21.9,
            "routeType": "fastest",
            "traffic": "true",
            "routeRepresentation": "polyline",
            "extendedRouteRepresentation": ["distance", "travelTime"],
            "instructionsType": "coded",
        }
        if query.alternatives and not query.via:
            params["maxAlternatives"] = query.alternatives
        # TomTom rejects past departure times and already defaults to now.
        if query.departure - datetime.now(UTC) >= timedelta(seconds=60):
            params["departAt"] = query.departure.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        if query.avoid_tolls:
            params["avoid"] = "tollRoads"
        return params

    def _get(self, url: str, params: dict[str, Any]) -> Any:
        try:
            return get_json(self._client, url, params, PROVIDER)
        except ProviderResponseError as error:
            status, body = error.status, error.body
        try:
            code = body["detailedError"]["code"]
            message = NO_ROUTE_MESSAGES.get(code)
        except _MALFORMED:
            message = None
        if message:
            raise NoRouteFound(message)
        if status == 429:
            raise ProviderUnavailable(PROVIDER, "rate limit reached")
        if status in (401, 403):
            raise ProviderUnavailable(PROVIDER, "API key rejected")
        raise ProviderUnavailable(PROVIDER, f"HTTP {status}")


def _route(raw: Any) -> Route:
    points: list[LatLon] = [
        (float(p["latitude"]), float(p["longitude"])) for leg in raw["legs"] for p in leg["points"]
    ]
    if len(points) < 2:
        raise ValueError("a route needs two points")
    summary = raw["summary"]
    length_m = float(summary["lengthInMeters"])
    along = list(accumulate((distance_mi(a, b) for a, b in pairwise(points)), initial=0.0))
    if progress := raw.get("progress"):
        meters, seconds = _from_progress(progress, along)
    else:
        total = along[-1]
        shares = [d / total if total else i / (len(along) - 1) for i, d in enumerate(along)]
        meters = [length_m * share for share in shares]
        seconds = [float(summary["travelTimeInSeconds"]) * share for share in shares]
    instructions = (raw.get("guidance") or {}).get("instructions", [])
    return Route(
        tuple(points),
        _cumulative([m / METERS_PER_MILE for m in meters]),
        _cumulative(seconds),
        _main_road(instructions, length_m),
    )


def _from_progress(progress: Any, along: list[float]) -> tuple[list[float], list[float]]:
    """Meters and seconds per point; points between two entries are split by distance."""
    entries = [
        (int(e["pointIndex"]), float(e["distanceInMeters"]), float(e["travelTimeInSeconds"]))
        for e in progress
    ]
    if entries[0][0] != 0 or entries[-1][0] != len(along) - 1:
        raise ValueError("progress must cover the whole route")
    meters, seconds = [entries[0][1]], [entries[0][2]]
    for (a, meters_a, seconds_a), (b, meters_b, seconds_b) in pairwise(entries):
        if b <= a:
            raise ValueError("progress is out of order")
        span = along[b] - along[a]
        for i in range(a + 1, b + 1):
            t = (along[i] - along[a]) / span if span else (i - a) / (b - a)
            meters.append(meters_a + (meters_b - meters_a) * t)
            seconds.append(seconds_a + (seconds_b - seconds_a) * t)
    return meters, seconds


def _cumulative(values: list[float]) -> tuple[float, ...]:
    """Starts at 0 and never goes back, which Route's lookups rely on."""
    return tuple(accumulate(values[1:], max, initial=0.0))


def _main_road(instructions: Any, length_m: float) -> str | None:
    named: list[tuple[float, str]] = []
    for step in instructions:
        if roads := step.get("roadNumbers"):
            road = next((r for r in roads if r.startswith("I-")), roads[0])
            named.append((float(step["routeOffsetInMeters"]), str(road)))
    totals: dict[str, float] = {}
    for (start, road), (end, _) in pairwise([*named, (length_m, "")]):
        totals[road] = totals.get(road, 0.0) + end - start
    return max(totals, key=totals.__getitem__) if totals else None


def _place(result: Any) -> Place | None:
    try:
        label = result["address"]["freeformAddress"]
        if result["type"] == "POI":
            label = f"{result['poi']['name']}, {label}"
        position = result["position"]
        return Place(str(label), (float(position["lat"]), float(position["lon"])))
    except _MALFORMED:
        return None
