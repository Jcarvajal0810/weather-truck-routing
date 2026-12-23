"""The whole live stack (HTTP, use case, caches, adapters) against recorded-shape replies."""

from datetime import datetime

import httpx
import pytest
import respx

from tests.factories import straight_route
from tests.test_api import CHICAGO, body, post
from trips.container import services
from trips.domain.geo import METERS_PER_MILE

TOMTOM = r"https://api\.tomtom\.com/routing/1/calculateRoute/.*"
OPEN_METEO = "https://api.open-meteo.com/v1/forecast"


def tomtom_route(bend):
    route = straight_route(300, bend=bend)
    end = len(route.points) - 1
    meters = round(route.distance_mi * METERS_PER_MILE)
    return {
        "summary": {"lengthInMeters": meters, "travelTimeInSeconds": round(route.duration_s)},
        "legs": [{"points": [{"latitude": a, "longitude": b} for a, b in route.points]}],
        "progress": [
            {"pointIndex": 0, "distanceInMeters": 0, "travelTimeInSeconds": 0},
            {
                "pointIndex": end,
                "distanceInMeters": meters,
                "travelTimeInSeconds": round(route.duration_s),
            },
        ],
    }


def open_meteo_reply(request):
    params = request.url.params
    start = params["start_hour"]
    first = int(datetime.fromisoformat(start + "+00:00").timestamp())
    hours = 60

    def one(lat):
        wind = 50 if float(lat) > 40.5 else 10
        return {
            "hourly": {
                "time": [first + 3600 * h for h in range(hours)],
                "wind_speed_10m": [wind] * hours,
                "wind_gusts_10m": [wind * 1.3] * hours,
                "rain": [0.0] * hours,
                "showers": [0.0] * hours,
                "snowfall": [0.0] * hours,
            }
        }

    return httpx.Response(200, json=[one(lat) for lat in params["latitude"].split(",")])


@pytest.fixture
def live(settings):
    settings.TRIPS_PROVIDER = "live"
    settings.TOMTOM_API_KEY = "test-key"
    services.cache_clear()
    yield
    services.cache_clear()


@respx.mock
def test_live_plan_and_cached_interval_change(live):
    routing = respx.get(url__regex=TOMTOM).respond(
        json={"routes": [tomtom_route(b) for b in (1.5, 0, -1.5)]}
    )
    weather = respx.get(OPEN_METEO).mock(side_effect=open_meteo_reply)

    first = post(body(origin={"label": "A", "lat": 40, "lon": -100}, destination=CHICAGO))
    assert first.status_code == 200
    data = first.json()
    assert data["demo"] is False
    assert len(data["routes"]) == 3
    assert data["routes"][-1]["milesByLevel"]["NO_TRAVEL"] > 100  # 50 mph with 42,000 lb
    assert data["routes"][0]["milesByLevel"]["NO_TRAVEL"] == 0
    asked = weather.call_count

    again = post(
        body(origin={"label": "A", "lat": 40, "lon": -100}, destination=CHICAGO, loadLb=42_000)
    )
    assert again.status_code == 200
    assert routing.call_count == 1
    assert weather.call_count == asked


@respx.mock
def test_live_failures_do_not_leak_the_key(live, caplog):
    respx.get(url__regex=TOMTOM).respond(403, json={"error": "bad key test-key"})
    response = post(body())
    assert response.status_code == 503
    assert "test-key" not in response.content.decode() + caplog.text
