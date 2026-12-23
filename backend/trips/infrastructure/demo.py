"""Offline providers: invented roads and invented weather, always labelled as such.

They let anyone run the app without an API key, and give screenshots and end-to-end
tests a storm that behaves the same every time. Enabled only with TRIPS_PROVIDER=demo.
"""

from collections.abc import Sequence
from datetime import datetime
from itertools import pairwise
from math import cos, exp, hypot, pi, sin

from trips.application.ports import NoRouteFound, Place, RouteQuery
from trips.domain.forecast import Forecast
from trips.domain.geo import LatLon, distance_mi
from trips.domain.routes import Route

ROAD_FACTOR = 1.12
CITIES = (
    ("Chicago, IL", (41.8781, -87.6298)),
    ("Denver, CO", (39.7392, -104.9903)),
    ("Dallas, TX", (32.7767, -96.7970)),
    ("Kansas City, MO", (39.0997, -94.5786)),
    ("Omaha, NE", (41.2565, -95.9345)),
    ("Minneapolis, MN", (44.9778, -93.2650)),
    ("Atlanta, GA", (33.7490, -84.3880)),
    ("Nashville, TN", (36.1627, -86.7816)),
    ("St. Louis, MO", (38.6270, -90.1994)),
    ("Salt Lake City, UT", (40.7608, -111.8910)),
    ("Los Angeles, CA", (34.0522, -118.2437)),
    ("Seattle, WA", (47.6062, -122.3321)),
    ("New York, NY", (40.7128, -74.0060)),
    ("Miami, FL", (25.7617, -80.1918)),
)


class DemoRouting:
    def routes(self, query: RouteQuery) -> list[Route]:
        length = distance_mi(query.origin, query.destination)
        if length < 1:
            raise NoRouteFound("Origin and destination are the same place.")
        shapes = [("I-80", 0.03, 63.0), ("US-36", -0.09, 57.0), ("I-70", -0.17, 62.0)]
        return [
            self._route(query, bend, mph, road)
            for road, bend, mph in shapes[: query.alternatives + 1]
        ]

    def _route(self, query: RouteQuery, bend: float, mph: float, road: str) -> Route:
        (lat1, lon1), (lat2, lon2) = query.origin, query.destination
        d_lat, d_lon = lat2 - lat1, lon2 - lon1
        side = 1 if d_lon >= 0 else -1  # Same corridor in both directions.
        count = 600
        points = []
        for i in range(count + 1):
            t = i / count
            envelope = sin(pi * t)
            wobble = 0.012 * sin(9 * pi * t + bend * 40) + 0.005 * sin(31 * pi * t)
            push = side * (bend * envelope**0.7 + wobble * envelope)
            points.append((lat1 + d_lat * t + d_lon * push, lon1 + d_lon * t - d_lat * push * 0.6))
        miles = [0.0]
        for a, b in pairwise(points):
            miles.append(miles[-1] + distance_mi(a, b) * ROAD_FACTOR)
        seconds = tuple(m / mph * 3600 for m in miles)
        return Route(tuple(points), tuple(miles), seconds, road)


class DemoGeocoding:
    def search(self, text: str, limit: int = 5) -> list[Place]:
        words = text.casefold().replace(",", " ").split()
        return [
            Place(name, point)
            for name, point in CITIES
            if all(word in name.casefold() for word in words)
        ][:limit]


class DemoWeather:
    """A winter storm crossing the plains eastward, with a rain band to its south."""

    def forecasts(
        self, points: Sequence[LatLon], start: datetime, hours: int
    ) -> list[Forecast | None]:
        return [self._forecast(point, start, hours) for point in points]

    def _forecast(self, point: LatLon, start: datetime, hours: int) -> Forecast:
        lat, lon = point
        wind, gust, rain, snow = [], [], [], []
        for hour in range(hours):
            storm_lat, storm_lon = 41.9 + 0.02 * hour, -101.5 + 0.27 * hour
            dx = (lon - storm_lon) * cos(lat * pi / 180)
            reach = hypot(dx, lat - storm_lat)
            core = exp(-((reach / 1.9) ** 2))
            ring = exp(-(((reach - 1.8) / 1.5) ** 2))
            ripple = 1 + 0.18 * sin(lat * 5 + hour * 0.3) * cos(lon * 4 - hour * 0.2)
            speed = 9 + (38 * ring + 8 * core) * ripple
            wind.append(round(speed, 1))
            gust.append(round(speed * 1.4, 1))
            snow.append(round(max(0.0, 1.9 * core * ripple - 0.05), 2))
            band = exp(-(((lat - storm_lat + 3.6) / 1.1) ** 2) - ((dx / 3.2) ** 2))
            rain.append(round(max(0.0, 0.42 * band * ripple - 0.02), 3))
        return Forecast(start, tuple(wind), tuple(gust), tuple(rain), tuple(snow))
