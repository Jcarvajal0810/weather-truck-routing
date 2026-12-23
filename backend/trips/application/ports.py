"""What the use case needs from the outside world."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from trips.domain.forecast import Forecast
from trips.domain.geo import LatLon
from trips.domain.routes import Route


@dataclass(frozen=True, slots=True)
class Place:
    label: str
    point: LatLon


@dataclass(frozen=True, slots=True)
class RouteQuery:
    origin: LatLon
    destination: LatLon
    departure: datetime
    """Timezone-aware."""
    load_lb: int
    alternatives: int = 2
    avoid_tolls: bool = False
    via: LatLon | None = None


class RoutingProvider(Protocol):
    def routes(self, query: RouteQuery) -> list[Route]:
        """Up to `alternatives + 1` routes, best first.

        Raises NoRouteFound when the points cannot be connected by a truck,
        and ProviderUnavailable when the service fails.
        """
        ...


class GeocodingProvider(Protocol):
    def search(self, text: str, limit: int = 5) -> list[Place]: ...


class WeatherProvider(Protocol):
    def forecasts(
        self, points: Sequence[LatLon], start: datetime, hours: int
    ) -> list[Forecast | None]:
        """One hourly forecast per point, in order, starting at `start` (a whole UTC hour).

        A point whose forecast could not be fetched is None. Raises ProviderUnavailable
        only when nothing could be fetched at all.
        """
        ...


class TripError(Exception):
    """Expected failure that the API reports to the user."""


class NoRouteFound(TripError):
    pass


class InvalidTrip(TripError):
    pass


class ProviderUnavailable(TripError):
    def __init__(self, provider: str, detail: str = "") -> None:
        super().__init__(f"{provider}: {detail}" if detail else provider)
        self.provider = provider
