from datetime import timedelta

import pytest

from tests.factories import START, make_forecast, straight_route
from trips.domain.corridor import heat_points, snap_points
from trips.domain.geo import simplify
from trips.domain.ranking import Verdict, recommend, summarize
from trips.domain.risk import RiskLevel
from trips.domain.routes import overlap, sample_checkpoints

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = RiskLevel


# --- RB-02 checkpoints -------------------------------------------------------


@pytest.mark.parametrize(("interval", "count"), [(10, 25), (25, 11), (50, 6)])
def test_rb02_checkpoints_every_interval_plus_destination(interval, count):
    route = straight_route(237)
    points = sample_checkpoints(route, interval)
    assert len(points) == count
    assert [p.mile for p in points[:3]] == [0, interval, 2 * interval]
    assert points[-1].mile == route.distance_mi
    assert sum(p.covered_mi for p in points) == pytest.approx(route.distance_mi)


def test_rb02_eta_follows_the_route_clock():
    halfway = sample_checkpoints(straight_route(240, mph=60), 10)[12]
    assert halfway.mile == 120
    assert halfway.seconds == pytest.approx(2 * 3600, rel=1e-3)


def test_route_shorter_than_the_interval_keeps_both_ends():
    assert [p.mile for p in sample_checkpoints(straight_route(8), 50)] == [
        0,
        pytest.approx(8, abs=0.1),
    ]


# --- forecast lookup ---------------------------------------------------------


def test_wind_is_interpolated_and_rain_uses_the_hour_being_driven():
    forecast = make_forecast(wind=[10, 20, 30], rain=[9, 0.2, 0.7], snow=[0, 0, 0], gust=[1, 2, 3])
    weather = forecast.at(START + timedelta(minutes=30))
    assert weather.wind_mph == 15
    assert weather.rain_in_hr == 0.2  # total for 12:00-13:00, stamped 13:00


def test_rb10_outside_or_missing_forecast_is_unknown():
    forecast = make_forecast(wind=[10, None, 30], rain=[0] * 3, snow=[0] * 3, gust=[0] * 3)
    assert forecast.at(START) is None
    assert forecast.at(START - timedelta(hours=1)) is None
    assert forecast.at(START + timedelta(hours=5)) is None


# --- RB-05 / RB-07 / RB-10 ranking -------------------------------------------


def route(low=0, moderate=0, high=0, severe=0, no_travel=0, unknown=0, minutes=600):
    parts = [(low, LOW), (moderate, MODERATE), (high, HIGH), (severe, SEVERE),
             (no_travel, NO_TRAVEL), (unknown, None)]  # fmt: skip
    return summarize(parts, minutes * 60)


def test_rb05_severe_miles_come_first():
    result = recommend([route(low=100, severe=10), route(high=300, minutes=900)])
    assert result.order == (1, 0)
    assert result.reason == "Fewest Severe miles: 0, against 10 on the next best route."


def test_rb05_then_high_then_average_then_time():
    assert recommend([route(low=90, high=10), route(moderate=100)]).order == (1, 0)
    assert recommend([route(low=50, moderate=50), route(low=90, moderate=10)]).order == (1, 0)
    by_time = recommend([route(low=100, minutes=640), route(low=90, minutes=600)])
    assert by_time.order == (1, 0)
    assert "40 min faster" in by_time.reason


def test_rb07_no_travel_ranks_below_any_severe():
    result = recommend([route(low=500, no_travel=1), route(severe=500)])
    assert result.order == (1, 0)
    assert result.verdict is Verdict.RECOMMENDED


def test_rb07_all_no_travel_means_do_not_travel():
    result = recommend([route(low=500, no_travel=20), route(low=500, no_travel=10)])
    assert result.verdict is Verdict.DO_NOT_TRAVEL
    assert result.order == (1, 0)


def test_rb10_unknown_miles_never_beat_checked_miles():
    assert recommend([route(unknown=300, minutes=1), route(low=300)]).order == (1, 0)
    assert recommend([route(low=295, unknown=5), route(severe=300)]).order == (0, 1)


def test_rb10_mostly_unknown_gives_no_recommendation():
    result = recommend([route(low=10, unknown=90)])
    assert result.verdict is Verdict.INSUFFICIENT_DATA


def test_average_risk_is_weighted_by_miles():
    assert route(low=75, high=25).average_risk == 0.5
    assert route(unknown=10).average_risk is None


# --- geometry ----------------------------------------------------------------


def test_simplify_keeps_corners_and_drops_collinear_points():
    line = [(0, 0), (0, 1), (0, 2), (1, 2), (2, 2)]
    assert simplify(line, 0.001) == [0, 2, 4]


def test_slices_join_without_gaps():
    r = straight_route(200, bend=0.5)
    first, second = r.slice(0, 95), r.slice(95, r.distance_mi)
    assert first[-1] == second[0]
    assert first[0][2] == 0
    assert second[-1][2] == pytest.approx(r.duration_s)


def test_overlap_tells_copies_from_real_alternatives():
    a, b = straight_route(300), straight_route(300, bend=1.0)
    assert overlap(a, a) == 1
    assert overlap(b, a) < 0.3


# --- weather point budget ----------------------------------------------------


@pytest.mark.parametrize(("interval", "spacing"), [(10, 20), (25, 25), (50, 25)])
def test_heat_points_reuse_the_checkpoints(interval, spacing):
    r = straight_route(500)
    found, points = heat_points([r], interval, 200)
    assert found == spacing
    if interval <= spacing:
        assert set(points) <= {c.point for c in sample_checkpoints(r, interval)}


def test_heat_points_respect_the_budget():
    r = straight_route(2800)
    spacing, points = heat_points([r, r, r], 25, 200)
    assert spacing == 50
    assert len(points) <= 200


def test_snapping_coarsens_until_it_fits():
    r = straight_route(3000)
    points = [c.point for c in sample_checkpoints(r, 10)]
    step, snapped = snap_points(points, 150)
    assert len(snapped) == len(points)
    assert len(set(snapped)) <= 150
    assert step > 0.05
