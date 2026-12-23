"""Hourly forecast for one location and how to read it at an arbitrary instant."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import floor

from .risk import Weather

type Series = tuple[float | None, ...]


@dataclass(frozen=True, slots=True)
class Forecast:
    start: datetime
    wind_mph: Series
    gust_mph: Series
    rain_in: Series
    snow_in: Series

    def at(self, moment: datetime) -> Weather | None:
        """Weather at `moment`, or None when the forecast does not cover it.

        Wind is an instant value, so it is interpolated between the two surrounding
        hours. Rain and snow are totals of the *preceding* hour, so the hour that
        contains `moment` is the one stamped at its end.
        """
        offset = (moment - self.start).total_seconds() / 3600
        if offset < 0:
            return None
        hour = floor(offset)
        wind = _between(self.wind_mph, hour, offset - hour)
        rain = _get(self.rain_in, hour + 1)
        snow = _get(self.snow_in, hour + 1)
        if wind is None or rain is None or snow is None:
            return None
        return Weather(wind, _get(self.gust_mph, hour + 1), rain, snow)


def _get(series: Series, index: int) -> float | None:
    return series[index] if index < len(series) else None


def _between(series: Series, hour: int, fraction: float) -> float | None:
    a, b = _get(series, hour), _get(series, hour + 1)
    if a is None or b is None:
        return None
    return a + (b - a) * fraction


def hour_floor(moment: datetime) -> datetime:
    return moment.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def hours_after(moment: datetime, hours: float) -> datetime:
    return moment + timedelta(hours=hours)
