from datetime import UTC, datetime, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

import pytest
from django.test import Client

from trips.application.ports import NoRouteFound, ProviderUnavailable
from trips.container import services

DENVER = {"label": "Denver, CO", "lat": 39.7392, "lon": -104.9903}
CHICAGO = {"label": "Chicago, IL", "lat": 41.8781, "lon": -87.6298}


def local(hours=2, zone="America/Denver"):
    moment = datetime.now(ZoneInfo(zone)) + timedelta(hours=hours)
    return moment.strftime("%Y-%m-%dT%H:%M")


def body(**changes):
    return {
        "origin": DENVER,
        "destination": CHICAGO,
        "departureLocal": local(),
        "loadLb": 42_000,
        "intervalMi": 25,
    } | changes


def post(payload):
    return Client().post("/api/trips/plan", payload, content_type="application/json")


def test_plan_contract():
    response = post(body())
    assert response.status_code == 200
    data = response.json()
    assert data["demo"] is True
    assert data["trip"]["originTimezone"] == "America/Denver"
    assert [r["rank"] for r in data["routes"]] == [1, 2, 3]
    assert data["routes"][0]["id"] == data["recommendation"]["routeId"]
    for route in data["routes"]:
        assert sum(route["milesByLevel"].values()) == pytest.approx(route["distanceMi"], abs=0.5)
        segments = route["segments"]
        assert segments[0]["from"] == 0
        assert segments[-1]["to"] == len(route["path"]) - 1
        assert all(a["to"] == b["from"] for a, b in pairwise(segments))
        assert route["checkpoints"][-1]["timezone"] == "America/Chicago"
        assert route["checkpoints"][-1]["eta"] == route["arrival"]
    heatmap = data["heatmap"]
    assert set(heatmap["layers"]) == {"risk", "wind", "rain", "snow"}
    for hours in heatmap["layers"].values():
        assert len(hours) == 49
        assert {len(row) for row in hours} == {len(heatmap["nodes"])}


def test_departure_is_read_as_origin_time():
    data = post(body(departureLocal=local(5))).json()
    departure = datetime.fromisoformat(data["trip"]["departure"])
    expected = datetime.now(UTC) + timedelta(hours=5)
    assert abs(departure - expected) < timedelta(minutes=2)


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"loadLb": 0}, "loadLb"),
        ({"loadLb": 80_001}, "loadLb"),
        ({"loadLb": "heavy"}, "loadLb"),
        ({"intervalMi": 5}, "intervalMi"),
        ({"departureLocal": "tomorrow"}, "departureLocal"),
        ({"departureLocal": "2026-02-30T10:00"}, "departureLocal"),
        ({"departureLocal": local(-24)}, "departureLocal"),
        ({"departureLocal": local(24 * 20)}, "departureLocal"),
        ({"destination": DENVER}, "destination"),
        ({"origin": {**DENVER, "lat": 999}}, "origin"),
        ({"origin": {**DENVER, "lat": "NaN"}}, "origin"),
        ({"origin": None}, "origin"),
        ({"admin": True}, "admin"),
    ],
)
def test_invalid_input_is_a_400_that_names_the_field(changes, field):
    response = post(body(**changes))
    assert response.status_code == 400
    assert response["Content-Type"] == "application/problem+json"
    assert response.json()["code"] == "INVALID_INPUT"
    assert field in response.json()["errors"]


@pytest.mark.parametrize("payload", ["[]", "{", '"x"'])
def test_malformed_bodies_are_not_server_errors(payload):
    response = Client().post("/api/trips/plan", payload, content_type="application/json")
    assert response.status_code == 400


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (NoRouteFound("No road."), 422, "NO_ROUTE"),
        (ProviderUnavailable("TomTom", "internal detail"), 503, "PROVIDER_UNAVAILABLE"),
    ],
)
def test_provider_errors_are_translated(monkeypatch, error, status, code):
    def fail(*_):
        raise error

    monkeypatch.setattr(type(services().plan_trip), "__call__", fail)
    response = post(body())
    assert response.status_code == status
    assert response.json()["code"] == code
    assert "internal detail" not in response.content.decode()


def test_unexpected_errors_are_generic(monkeypatch):
    def fail(*_):
        raise RuntimeError("secret")

    monkeypatch.setattr(type(services().plan_trip), "__call__", fail)
    response = Client(raise_request_exception=False).post(
        "/api/trips/plan", body(), content_type="application/json"
    )
    assert response.status_code == 500
    assert "secret" not in response.content.decode()
    assert response.json()["requestId"] == response["X-Request-Id"]


def test_plan_is_rate_limited():
    codes = [post({}).status_code for _ in range(21)]
    assert codes[:20] == [400] * 20
    assert codes[20] == 429


def test_places():
    response = Client().get("/api/places", {"q": "denv"})
    assert response.json() == {"places": [DENVER]}
    assert Client().get("/api/places", {"q": "d"}).status_code == 400


def test_health_schema_and_404():
    assert Client().get("/api/health").json()["status"] == "ok"
    assert Client().get("/api/schema").status_code == 200
    assert Client().get("/nope").json()["code"] == "NOT_FOUND"
