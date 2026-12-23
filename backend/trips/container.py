"""The only place that knows which implementation is behind each port."""

from dataclasses import dataclass
from functools import lru_cache

from django.conf import settings
from django.core.cache import cache

from trips.application.plan_trip import PlanTrip
from trips.application.ports import GeocodingProvider
from trips.infrastructure.cached import CachedGeocoding, CachedRouting, CachedWeather


@dataclass(frozen=True, slots=True)
class Services:
    plan_trip: PlanTrip
    geocoding: GeocodingProvider
    demo: bool


@lru_cache(maxsize=1)
def services() -> Services:
    if settings.TRIPS_PROVIDER == "demo":
        from trips.infrastructure.demo import DemoGeocoding, DemoRouting, DemoWeather

        return Services(PlanTrip(DemoRouting(), DemoWeather()), DemoGeocoding(), demo=True)

    from trips.infrastructure.open_meteo import OpenMeteo
    from trips.infrastructure.tomtom import TomTom

    tomtom = TomTom(settings.TOMTOM_API_KEY)
    return Services(
        PlanTrip(CachedRouting(tomtom, cache), CachedWeather(OpenMeteo(), cache)),
        CachedGeocoding(tomtom, cache),
        demo=False,
    )
