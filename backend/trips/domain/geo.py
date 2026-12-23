"""Small geodesy helpers. Distances are statute miles, points are (lat, lon)."""

from bisect import bisect_right
from collections.abc import Sequence
from math import asin, cos, hypot, radians, sin, sqrt

type LatLon = tuple[float, float]

EARTH_RADIUS_MI = 3958.7613
MILES_PER_DEGREE_LAT = 69.0
METERS_PER_MILE = 1609.344


def distance_mi(a: LatLon, b: LatLon) -> float:
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * asin(min(1.0, sqrt(h)))


def interpolate(x: float, xs: Sequence[float], ys: Sequence[float]) -> float:
    """Piecewise-linear lookup of y at x. `xs` must be non-decreasing."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    i = bisect_right(xs, x) - 1
    span = xs[i + 1] - xs[i]
    t = (x - xs[i]) / span if span else 0.0
    return ys[i] + (ys[i + 1] - ys[i]) * t


def simplify(points: Sequence[LatLon], tolerance_deg: float) -> list[int]:
    """Douglas-Peucker. Returns the indices to keep (iterative, so no recursion limit)."""
    if len(points) <= 2:
        return list(range(len(points)))
    lon_scale = cos(radians(points[0][0]))
    flat = [(lon * lon_scale, lat) for lat, lon in points]
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        (ax, ay), (bx, by) = flat[first], flat[last]
        dx, dy = bx - ax, by - ay
        length_sq = dx * dx + dy * dy
        worst, worst_at = tolerance_deg, None
        for i in range(first + 1, last):
            px, py = flat[i]
            t = ((px - ax) * dx + (py - ay) * dy) / length_sq if length_sq else 0.0
            t = min(1.0, max(0.0, t))
            gap = hypot(px - ax - t * dx, py - ay - t * dy)
            if gap > worst:
                worst, worst_at = gap, i
        if worst_at is not None:
            keep.add(worst_at)
            stack += [(first, worst_at), (worst_at, last)]
    return sorted(keep)
