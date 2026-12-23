"""A drivable route and the checkpoints sampled along it."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from itertools import pairwise

from .geo import LatLon, distance_mi, interpolate, simplify

PATH_TOLERANCE_DEG = 0.0008
"""About 90 m: invisible at trip zoom levels, and cuts the payload by ~10x."""


@dataclass(frozen=True, slots=True)
class Route:
    """`miles` and `seconds` are cumulative, one entry per point."""

    points: tuple[LatLon, ...]
    miles: tuple[float, ...]
    seconds: tuple[float, ...]
    via: str | None = None

    @property
    def distance_mi(self) -> float:
        return self.miles[-1]

    @property
    def duration_s(self) -> float:
        return self.seconds[-1]

    def point_at(self, mile: float) -> LatLon:
        i = min(max(bisect_right(self.miles, mile) - 1, 0), len(self.miles) - 2)
        a, b = self.points[i], self.points[i + 1]
        t = interpolate(mile, self.miles[i : i + 2], (0.0, 1.0))
        return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t

    def seconds_at(self, mile: float) -> float:
        return interpolate(mile, self.miles, self.seconds)

    def slice(self, start_mi: float, end_mi: float) -> list[tuple[float, float, float]]:
        """Simplified (lat, lon, seconds) vertices between two miles, both ends included."""
        first = bisect_right(self.miles, start_mi)
        last = bisect_left(self.miles, end_mi)
        points = [self.point_at(start_mi), *self.points[first:last], self.point_at(end_mi)]
        times = [self.seconds_at(start_mi), *self.seconds[first:last], self.seconds_at(end_mi)]
        return [(*points[i], times[i]) for i in simplify(points, PATH_TOLERANCE_DEG)]


@dataclass(frozen=True, slots=True)
class Checkpoint:
    mile: float
    point: LatLon
    seconds: float
    start_mi: float
    end_mi: float

    @property
    def covered_mi(self) -> float:
        """Route miles this checkpoint stands for: everything closer to it than to the next."""
        return self.end_mi - self.start_mi


def sample_checkpoints(route: Route, interval_mi: int) -> list[Checkpoint]:
    """Origin, every `interval_mi`, and the destination. Coverage adds up to the full route."""
    total = route.distance_mi
    miles = [0.0]
    while miles[-1] + interval_mi < total:
        miles.append(miles[-1] + interval_mi)
    miles.append(total)

    borders = [0.0, *((a + b) / 2 for a, b in pairwise(miles)), total]
    return [
        Checkpoint(mile, route.point_at(mile), route.seconds_at(mile), start, end)
        for mile, start, end in zip(miles, borders, borders[1:], strict=False)
    ]


def overlap(candidate: Route, other: Route, probes: int = 60, within_mi: float = 1.0) -> float:
    """Share of the candidate that runs along `other` (0 to 1)."""
    step = max(other.distance_mi / 1500, 0.25)
    count = int(other.distance_mi / step) + 1
    reference = _resample(other, count)
    reach = within_mi + step / 2
    hits = sum(
        any(abs(p[0] - q[0]) * 69 <= reach and distance_mi(p, q) <= reach for q in reference)
        for p in _resample(candidate, probes)
    )
    return hits / probes


def _resample(route: Route, count: int) -> list[LatLon]:
    return [route.point_at(route.distance_mi * i / max(count - 1, 1)) for i in range(count)]
