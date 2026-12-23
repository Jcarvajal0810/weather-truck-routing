"""Where to ask for weather, keeping the number of distinct places within a quota."""

from collections.abc import Iterable, Sequence

from .geo import LatLon
from .routes import Route, sample_checkpoints

SNAP_STEPS_DEG = (0.05, 0.1, 0.2, 0.3, 0.4, 0.6)


def heat_points(
    routes: Sequence[Route], interval_mi: int, max_points: int
) -> tuple[int, list[LatLon]]:
    """Evenly spaced points along the routes for the heatmap, and their spacing in miles.

    The spacing lines up with the checkpoints (every 20 mi for the 10 mi interval, every
    25 mi otherwise), so the heatmap reuses their forecasts and agrees with them.
    """
    spacing = 20 if interval_mi == 10 else 25
    while True:
        points = [c.point for route in routes for c in sample_checkpoints(route, spacing)]
        if len(points) <= max_points:
            return spacing, points
        spacing *= 2


def snap_points(points: Iterable[LatLon], max_points: int) -> tuple[float, list[LatLon]]:
    """Round points so that neighbours share one forecast. Returns one entry per input."""
    points = list(points)
    step, snapped = SNAP_STEPS_DEG[0], points
    for step in SNAP_STEPS_DEG:
        snapped = [
            (round(round(lat / step) * step, 4), round(round(lon / step) * step, 4))
            for lat, lon in points
        ]
        if len(set(snapped)) <= max_points:
            break
    return step, snapped
