from datetime import UTC, datetime
from itertools import pairwise

from trips.domain.forecast import Forecast
from trips.domain.geo import distance_mi
from trips.domain.routes import Route

START = datetime(2027, 1, 10, 12, tzinfo=UTC)


def make_route(points, mph=60.0, via=None):
    miles = [0.0]
    for a, b in pairwise(points):
        miles.append(miles[-1] + distance_mi(a, b))
    return Route(tuple(points), tuple(miles), tuple(m / mph * 3600 for m in miles), via)


def straight_route(length_mi, lat=40.0, mph=60.0, bend=0.0, n=200):
    """West to east. `bend` pushes the middle north, in degrees."""
    end = length_mi / distance_mi((lat, 0), (lat, 1))
    pts = [(lat + bend * 4 * (i / n) * (1 - i / n), -100 + end * i / n) for i in range(n + 1)]
    return make_route(pts, mph)


def make_forecast(hours=80, wind=5.0, rain=0.0, snow=0.0, gust=10.0, start=START):
    def series(v):
        return tuple(v) if isinstance(v, list | tuple) else (float(v),) * hours

    return Forecast(start, series(wind), series(gust), series(rain), series(snow))
