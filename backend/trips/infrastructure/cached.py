"""Caching decorators for the providers. They respect free-tier quotas and make
changing the sampling interval or the load almost instant."""

import hashlib
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime

from django.core.cache import BaseCache

from trips.application.ports import (
    GeocodingProvider,
    Place,
    RouteQuery,
    RoutingProvider,
    WeatherProvider,
)
from trips.domain.forecast import Forecast
from trips.domain.geo import LatLon
from trips.domain.routes import Route

ROUTES_TTL_S = 15 * 60
WEATHER_TTL_S = 30 * 60
PLACES_TTL_S = 24 * 3600


def _key(prefix: str, *parts: object) -> str:
    digest = hashlib.sha256(repr(parts).encode()).hexdigest()
    return f"{prefix}:{digest}"


class CachedRouting:
    def __init__(self, inner: RoutingProvider, cache: BaseCache) -> None:
        self._inner = inner
        self._cache = cache

    def routes(self, query: RouteQuery) -> list[Route]:
        minute = query.departure.replace(second=0, microsecond=0)
        key = _key("routes", replace(query, departure=minute))
        cached: list[Route] | None = self._cache.get(key)
        if cached is None:
            cached = self._inner.routes(query)
            self._cache.set(key, cached, ROUTES_TTL_S)
        return cached


class CachedGeocoding:
    def __init__(self, inner: GeocodingProvider, cache: BaseCache) -> None:
        self._inner = inner
        self._cache = cache

    def search(self, text: str, limit: int = 5) -> list[Place]:
        key = _key("places", text.casefold(), limit)
        cached: list[Place] | None = self._cache.get(key)
        if cached is None:
            cached = self._inner.search(text, limit)
            self._cache.set(key, cached, PLACES_TTL_S)
        return cached


class CachedWeather:
    """Caches per location, so a new trip only asks for the places it adds."""

    def __init__(self, inner: WeatherProvider, cache: BaseCache) -> None:
        self._inner = inner
        self._cache = cache

    def forecasts(
        self, points: Sequence[LatLon], start: datetime, hours: int
    ) -> list[Forecast | None]:
        keys = {point: _key("weather", point, start, hours) for point in points}
        known: dict[str, Forecast] = self._cache.get_many(keys.values())
        missing = [point for point in keys if keys[point] not in known]
        if missing:
            fetched = self._inner.forecasts(missing, start, hours)
            fresh = {
                keys[point]: forecast
                for point, forecast in zip(missing, fetched, strict=True)
                if forecast is not None
            }
            self._cache.set_many(fresh, WEATHER_TTL_S)
            known.update(fresh)
        return [known.get(keys[point]) for point in points]
