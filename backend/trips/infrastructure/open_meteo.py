"""Open-Meteo hourly forecasts, fetched in chunks of coordinates."""

import time as time_module
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, time, timedelta
from itertools import batched
from typing import Any

import httpx

from trips.application.ports import ProviderUnavailable
from trips.domain.forecast import Forecast, Series
from trips.domain.geo import LatLon
from trips.infrastructure.http_client import ProviderResponseError, get_json

PROVIDER = "Open-Meteo"
CHUNK_SIZE = 100
WORKERS = 4
HORIZON_DAYS = 15
RATE_LIMITED = "rate limit reached"
CM_TO_IN = 1 / 2.54
VARIABLES = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")


_sleep = time_module.sleep


def _utc_now() -> datetime:
    return datetime.now(UTC)


class OpenMeteo:
    def __init__(
        self,
        client: httpx.Client | None = None,
        base_url: str = "https://api.open-meteo.com/v1/forecast",
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._client = client or httpx.Client(timeout=httpx.Timeout(20.0, connect=5.0))
        self._base_url = base_url
        self._now = now

    def forecasts(
        self, points: Sequence[LatLon], start: datetime, hours: int
    ) -> list[Forecast | None]:
        if not points:
            return []
        last_day = self._now().astimezone(UTC).date() + timedelta(days=HORIZON_DAYS)
        horizon = datetime.combine(last_day, time(23), UTC)
        first = start.astimezone(UTC)
        if first > horizon:
            return [None] * len(points)
        end = min(first + timedelta(hours=hours - 1), horizon)
        window = {
            "start_hour": first.strftime("%Y-%m-%dT%H:%M"),
            "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
        }

        chunks = list(batched(points, CHUNK_SIZE, strict=False))
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            outcomes = list(pool.map(lambda chunk: self._chunk(chunk, window), chunks))

        failures = [outcome for outcome in outcomes if isinstance(outcome, str)]
        # Out of quota is temporary: better to say so than to show half a trip as unknown.
        if RATE_LIMITED in failures:
            raise ProviderUnavailable(PROVIDER, RATE_LIMITED)
        if len(failures) == len(chunks):
            raise ProviderUnavailable(PROVIDER, failures[0])
        results: list[Forecast | None] = []
        for chunk, outcome in zip(chunks, outcomes, strict=True):
            results += [None] * len(chunk) if isinstance(outcome, str) else outcome
        return results

    def _chunk(self, points: Sequence[LatLon], window: dict[str, str]) -> list[Forecast] | str:
        """The chunk's forecasts, or why it failed."""
        params = {
            "latitude": ",".join(str(lat) for lat, _ in points),
            "longitude": ",".join(str(lon) for _, lon in points),
            "hourly": ",".join(VARIABLES),
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timeformat": "unixtime",
            "timezone": "GMT",
            **window,
        }
        try:
            data = self._get(params)
        except ProviderResponseError as error:
            return RATE_LIMITED if error.status == 429 else f"HTTP {error.status}"
        except ProviderUnavailable as error:
            return str(error).removeprefix(f"{PROVIDER}: ")
        items = data if isinstance(data, list) else [data]
        if len(items) != len(points):
            return "unexpected response"
        try:
            return [_forecast(item) for item in items]
        except (KeyError, TypeError, ValueError, IndexError, OverflowError, AttributeError):
            return "unexpected response"

    def _get(self, params: dict[str, str]) -> Any:
        """Waits out the per-minute quota once. The hourly and daily ones fail at once."""
        try:
            return get_json(self._client, self._base_url, params, PROVIDER)
        except ProviderResponseError as error:
            if not _is_minute_limit(error):
                raise
        _sleep(61 - self._now().second)
        return get_json(self._client, self._base_url, params, PROVIDER)


def _is_minute_limit(error: ProviderResponseError) -> bool:
    reason = error.body.get("reason", "") if isinstance(error.body, dict) else ""
    return error.status == 429 and "minute" in str(reason).lower()


def _forecast(item: Any) -> Forecast:
    hourly = item["hourly"]
    # Snow is the one variable whose metric unit is cm. Trust the unit the response declares.
    snow_scale = CM_TO_IN if item.get("hourly_units", {}).get("snowfall") == "cm" else 1.0
    # Open-Meteo's `rain` leaves out convective showers, so both make up the liquid total.
    rain: Series = tuple(
        None if r is None or s is None else r + s
        for r, s in zip(hourly["rain"], hourly["showers"], strict=True)
    )
    return Forecast(
        start=datetime.fromtimestamp(hourly["time"][0], UTC),
        wind_mph=tuple(hourly["wind_speed_10m"]),
        gust_mph=tuple(hourly["wind_gusts_10m"]),
        rain_in=rain,
        snow_in=tuple(None if s is None else s * snow_scale for s in hourly["snowfall"]),
    )
