from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx

from trips.application.ports import ProviderUnavailable
from trips.infrastructure import http_client, open_meteo
from trips.infrastructure.open_meteo import OpenMeteo

URL = "https://api.open-meteo.com/v1/forecast"
NOW = datetime(2027, 1, 10, 9, 30, tzinfo=UTC)
START = datetime(2027, 1, 10, 12, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr(http_client, "_sleep", lambda _: None)


def provider():
    return OpenMeteo(now=lambda: NOW)


def item(wind=1.0, rain=(0.1, 0.2), showers=(0.3, None)):
    return {
        "hourly": {
            "time": [int(START.timestamp()), int(START.timestamp()) + 3600],
            "wind_speed_10m": [wind, None],
            "wind_gusts_10m": [2.0, 3.0],
            "rain": list(rain),
            "showers": list(showers),
            "snowfall": [0.5, 0.0],
        }
    }


def echo(request):
    """One item per requested point, with the latitude as wind speed."""
    items = [item(float(lat)) for lat in request.url.params["latitude"].split(",")]
    return httpx.Response(200, json=items if len(items) > 1 else items[0])


def points(n):
    return [(float(i), -100.0) for i in range(n)]


@respx.mock
def test_request_and_parsing():
    route = respx.get(URL).mock(side_effect=echo)
    [forecast] = provider().forecasts([(40.5, -99.25)], START, 48)
    assert forecast is not None
    assert forecast.start == START
    assert forecast.wind_mph == (40.5, None)
    assert forecast.gust_mph == (2.0, 3.0)
    assert forecast.rain_in == (pytest.approx(0.4), None)
    assert forecast.snow_in == (0.5, 0.0)
    assert dict(route.calls.last.request.url.params) == {
        "latitude": "40.5",
        "longitude": "-99.25",
        "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "timezone": "GMT",
        "start_hour": "2027-01-10T12:00",
        "end_hour": "2027-01-12T11:00",
    }


def test_missing_rain_makes_the_total_unknown():
    with respx.mock:
        respx.get(URL).respond(json=item(rain=(None, 0.2), showers=(0.1, 0.1)))
        [forecast] = provider().forecasts(points(1), START, 2)
    assert forecast is not None
    assert forecast.rain_in == (None, pytest.approx(0.3))


@respx.mock
def test_chunks_keep_order():
    route = respx.get(URL).mock(side_effect=echo)
    results = provider().forecasts(points(250), START, 2)
    assert route.call_count == 3
    assert [f.wind_mph[0] for f in results if f] == [float(i) for i in range(250)]


@pytest.mark.parametrize(
    "failure",
    [
        httpx.Response(500),
        httpx.Response(200, json=[item()]),
        httpx.Response(200, text="oops"),
        httpx.Response(200, json=[{}] * 100),
        httpx.ConnectError("down"),
    ],
)
@respx.mock
def test_a_failed_chunk_only_blanks_its_points(failure):
    def answer(request):
        if not request.url.params["latitude"].startswith("100.0,"):
            return echo(request)
        if isinstance(failure, Exception):
            raise failure
        return failure

    respx.get(URL).mock(side_effect=answer)
    results = provider().forecasts(points(250), START, 2)
    assert len(results) == 250
    assert [i for i, f in enumerate(results) if f is None] == list(range(100, 200))


@pytest.mark.parametrize(("status", "detail"), [(429, "rate limit reached"), (503, "HTTP 503")])
@respx.mock
def test_all_chunks_failing_raises(status, detail):
    respx.get(URL).respond(status)
    with pytest.raises(ProviderUnavailable, match=f"Open-Meteo: {detail}"):
        provider().forecasts(points(150), START, 2)


@respx.mock
def test_failed_request_is_retried():
    route = respx.get(URL)
    route.side_effect = [httpx.Response(502), httpx.Response(200, json=item())]
    assert provider().forecasts(points(1), START, 2)[0] is not None
    assert route.call_count == 2


@respx.mock
def test_end_is_clamped_to_the_horizon():
    route = respx.get(URL).mock(side_effect=echo)
    provider().forecasts(points(1), START, 1000)
    assert route.calls.last.request.url.params["end_hour"] == "2027-01-25T23:00"


@respx.mock
def test_nothing_is_requested_beyond_the_horizon_or_without_points():
    route = respx.get(URL)
    beyond = datetime(2027, 1, 25, 23, tzinfo=UTC) + timedelta(hours=1)
    assert provider().forecasts(points(3), beyond, 5) == [None] * 3
    assert provider().forecasts([], START, 5) == []
    assert not route.called


@respx.mock
def test_snow_in_centimeters_is_converted():
    metric = item() | {"hourly_units": {"snowfall": "cm"}}
    respx.get(URL).respond(json=metric)
    [forecast] = provider().forecasts([(40.0, -99.0)], START, 2)
    assert forecast is not None
    assert forecast.snow_in[0] == pytest.approx(0.5 / 2.54)


LIMIT = {"error": True, "reason": "Minutely API request limit exceeded. Try again in one minute."}


@respx.mock
def test_minute_limit_is_waited_out_once(monkeypatch):
    waits = []
    monkeypatch.setattr(open_meteo, "_sleep", waits.append)
    respx.get(URL).side_effect = [httpx.Response(429, json=LIMIT), httpx.Response(200, json=item())]
    [forecast] = provider().forecasts(points(1), START, 2)
    assert forecast is not None
    assert waits == [61]


@respx.mock
def test_daily_limit_fails_without_waiting(monkeypatch):
    waits = []
    monkeypatch.setattr(open_meteo, "_sleep", waits.append)
    respx.get(URL).respond(429, json={"reason": "Daily API request limit exceeded."})
    with pytest.raises(ProviderUnavailable, match="rate limit reached"):
        provider().forecasts(points(1), START, 2)
    assert waits == []


@respx.mock
def test_a_partly_limited_plan_is_an_error_not_unknown_weather():
    def reply(request):
        limited = request.url.params["latitude"].startswith("0.0")
        return httpx.Response(429, json={}) if limited else echo(request)

    respx.get(URL).mock(side_effect=reply)
    with pytest.raises(ProviderUnavailable, match="rate limit reached"):
        provider().forecasts(points(150), START, 2)
