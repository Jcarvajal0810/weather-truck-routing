import logging
import traceback
from datetime import UTC, datetime, timedelta, timezone

import httpx
import pytest
import respx

from trips.application.ports import NoRouteFound, ProviderUnavailable, RouteQuery
from trips.domain.geo import METERS_PER_MILE
from trips.infrastructure import http_client
from trips.infrastructure.tomtom import TomTom

KEY = "s3cr3t-key"
ROUTING = r"https://api\.tomtom\.com/routing/.*"
SEARCH = r"https://api\.tomtom\.com/search/.*"
FUTURE = datetime(2099, 1, 1, 12, 30, tzinfo=timezone(timedelta(hours=-5)))


@pytest.fixture(autouse=True)
def sleeps(monkeypatch):
    calls = []
    monkeypatch.setattr(http_client, "_sleep", calls.append)
    return calls


def query(**changes):
    values = {"origin": (40.0, -100.0), "destination": (40.0, -97.0), "departure": FUTURE}
    return RouteQuery(**{**values, "load_lb": 10_000, **changes})


def raw_route(legs=None, progress=None, instructions=(), length=3000, duration=300):
    legs = legs or [[(40, -100), (40, -99)]]
    return {
        "summary": {"lengthInMeters": length, "travelTimeInSeconds": duration},
        "legs": [{"points": [{"latitude": a, "longitude": o} for a, o in leg]} for leg in legs],
        "progress": progress,
        "guidance": {"instructions": list(instructions)},
    }


def entry(index, meters, seconds):
    return {"pointIndex": index, "distanceInMeters": meters, "travelTimeInSeconds": seconds}


def route_for(raw):
    with respx.mock:
        respx.get(url__regex=ROUTING).respond(json={"routes": [raw]})
        return TomTom(KEY).routes(query())[0]


@respx.mock
def test_route_request():
    route = respx.get(url__regex=ROUTING).respond(json={"routes": [raw_route()]})
    TomTom(KEY).routes(query())
    url = route.calls.last.request.url
    assert url.path.endswith("/calculateRoute/40.000000,-100.000000:40.000000,-97.000000/json")
    params = url.params
    assert params["vehicleWeight"] == str(round(45_000 * 0.45359237))
    assert params.get_list("extendedRouteRepresentation") == ["distance", "travelTime"]
    assert params["departAt"] == "2099-01-01T17:30:00Z"
    assert params["maxAlternatives"] == "2"
    assert "avoid" not in params
    expected = {
        "key": KEY,
        "travelMode": "truck",
        "vehicleCommercial": "true",
        "vehicleHeight": "4.11",
        "vehicleWidth": "2.6",
        "vehicleLength": "21.9",
        "routeType": "fastest",
        "traffic": "true",
        "routeRepresentation": "polyline",
        "instructionsType": "coded",
    }
    assert expected.items() <= dict(params).items()


@respx.mock
def test_route_request_with_via_tolls_and_imminent_departure():
    route = respx.get(url__regex=ROUTING).respond(json={"routes": [raw_route()]})
    soon = datetime.now(UTC) + timedelta(seconds=30)
    TomTom(KEY).routes(query(via=(41.0, -98.0), avoid_tolls=True, departure=soon))
    url = route.calls.last.request.url
    assert ":41.000000,-98.000000:" in url.path
    assert url.params["avoid"] == "tollRoads"
    assert "departAt" not in url.params
    assert "maxAlternatives" not in url.params


@respx.mock
def test_zero_alternatives_omits_parameter():
    route = respx.get(url__regex=ROUTING).respond(json={"routes": [raw_route()]})
    TomTom(KEY).routes(query(alternatives=0))
    assert "maxAlternatives" not in route.calls.last.request.url.params


def test_legs_are_concatenated_and_sparse_progress_is_interpolated():
    legs = [[(40, -100), (40, -99.5), (40, -99)], [(40, -99), (40, -97)]]
    progress = [entry(0, 0, 0), entry(2, 1000, 100), entry(4, 3000, 500)]
    route = route_for(raw_route(legs, progress))
    assert len(route.points) == 5
    assert [m * METERS_PER_MILE for m in route.miles] == pytest.approx(
        [0, 500, 1000, 1000, 3000], rel=1e-3
    )
    assert route.seconds == pytest.approx((0, 50, 100, 100, 500), rel=1e-3)


def test_interpolation_follows_distance_and_never_decreases():
    legs = [[(40, -100), (40, -99), (40, -96), (40, -95)]]
    progress = [entry(0, 0, 0), entry(2, 4000, 400), entry(3, 3999, 399)]
    route = route_for(raw_route(legs, progress))
    assert route.seconds == pytest.approx((0, 100, 400, 400), rel=1e-3)
    assert route.miles[3] == route.miles[2]


@pytest.mark.parametrize("progress", [None, []])
def test_without_progress_speed_is_constant(progress):
    legs = [[(40, -100), (40, -99), (40, -96)]]
    route = route_for(raw_route(legs, progress, length=4000, duration=800))
    assert route.distance_mi * METERS_PER_MILE == pytest.approx(4000)
    assert route.seconds == pytest.approx((0, 200, 800), rel=1e-3)


def step(offset, *roads):
    return {"routeOffsetInMeters": offset} | ({"roadNumbers": list(roads)} if roads else {})


def test_via_is_the_longest_road_preferring_interstates():
    instructions = [step(0, "US-30", "I-80"), step(500), step(1200, "US-6"), step(2000, "I-80")]
    assert route_for(raw_route(instructions=instructions)).via == "I-80"
    assert route_for(raw_route(instructions=[step(0, "US-6", "CO-2")])).via == "US-6"
    assert route_for(raw_route(instructions=[step(0)])).via is None


@pytest.mark.parametrize(
    ("status", "code", "error", "message"),
    [
        (400, "NO_ROUTE_FOUND", NoRouteFound, "No truck route"),
        (400, "MAP_MATCHING_FAILURE", NoRouteFound, "not near a road a truck can use"),
        (429, None, ProviderUnavailable, "rate limit reached"),
        (401, None, ProviderUnavailable, "API key rejected"),
        (403, None, ProviderUnavailable, "API key rejected"),
        (500, "OTHER", ProviderUnavailable, "HTTP 500"),
    ],
)
@respx.mock
def test_errors_are_translated_without_the_key(status, code, error, message):
    body = {"detailedError": {"code": code, "message": KEY}} if code else None
    respx.get(url__regex=ROUTING).respond(status, json=body)
    with pytest.raises(error, match=message) as caught:
        TomTom(KEY).routes(query())
    assert KEY not in "".join(traceback.format_exception(caught.value))


@respx.mock
def test_transport_error_is_retried_once_and_hides_the_url(sleeps):
    route = respx.get(url__regex=ROUTING).mock(side_effect=httpx.ConnectError(f"boom key={KEY}"))
    with pytest.raises(ProviderUnavailable, match="connection failed") as caught:
        TomTom(KEY).routes(query())
    assert route.call_count == 2
    assert sleeps == [0.3]
    assert KEY not in "".join(traceback.format_exception(caught.value))


@pytest.mark.parametrize("status", [502, 503, 504])
@respx.mock
def test_gateway_errors_are_retried(status):
    route = respx.get(url__regex=ROUTING)
    route.side_effect = [
        httpx.Response(status),
        httpx.Response(200, json={"routes": [raw_route()]}),
    ]
    assert TomTom(KEY).routes(query())
    assert route.call_count == 2
    route.side_effect = [httpx.Response(status), httpx.Response(status)]
    with pytest.raises(ProviderUnavailable, match=f"HTTP {status}"):
        TomTom(KEY).routes(query())


@pytest.mark.parametrize("response", [{"text": "<html>"}, {"json": {"nope": 1}}])
@respx.mock
def test_unreadable_response(response):
    respx.get(url__regex=ROUTING).respond(200, **response)
    with pytest.raises(ProviderUnavailable):
        TomTom(KEY).routes(query())


@respx.mock
def test_key_is_redacted_from_logs(caplog):
    respx.get(url__regex=ROUTING).respond(json={"routes": [raw_route()]})
    with caplog.at_level(logging.DEBUG, logger="httpx"):
        TomTom(KEY).routes(query())
    assert "key=***" in caplog.text
    assert KEY not in caplog.text


def result(address, kind="Geography", name=None, lat=1.0):
    item = {
        "type": kind,
        "address": {"freeformAddress": address},
        "position": {"lat": lat, "lon": 2.0},
    }
    return item | ({"poi": {"name": name}} if name else {})


@respx.mock
def test_search():
    results = [
        result("Omaha, NE", "POI", "Depot"),
        result("Denver, CO"),
        result("Denver, CO", lat=9.0),
        {"type": "POI", "address": {}},
        result("Broken", "POI"),
        None,
    ]
    route = respx.get(url__regex=SEARCH).respond(json={"results": results})
    places = TomTom(KEY).search("a/b ?#", limit=3)
    assert [(p.label, p.point) for p in places] == [
        ("Depot, Omaha, NE", (1.0, 2.0)),
        ("Denver, CO", (1.0, 2.0)),
    ]
    url = route.calls.last.request.url
    assert url.raw_path.startswith(b"/search/2/search/a%2Fb%20%3F%23.json?")
    expected = {"key": KEY, "typeahead": "true", "limit": "3", "countrySet": "US,CA,MX"}
    assert (expected | {"language": "en-US"}).items() <= dict(url.params).items()


def test_default_timeouts():
    timeout = TomTom(KEY)._client.timeout
    assert (timeout.read, timeout.connect) == (25.0, 5.0)
