from dataclasses import replace

import pytest

from tests.factories import START, make_forecast, straight_route
from trips.application.plan_trip import PlanTrip, TripRequest
from trips.application.ports import NoRouteFound, Place, ProviderUnavailable
from trips.domain.ranking import Verdict
from trips.domain.risk import RiskLevel

REQUEST = TripRequest(
    Place("A", (40.0, -100.0)), Place("B", (40.0, -94.0)), START, 42_000, interval_mi=25
)


class FakeRouting:
    """Answers the main query with `main`, and each forced variant with the next `extra`."""

    def __init__(self, main, extra=()):
        self.main, self.extra, self.queries = main, list(extra), []

    def routes(self, query):
        self.queries.append(query)
        if query.alternatives:
            return self.main
        if not self.extra:
            raise NoRouteFound("nope")
        return [self.extra.pop(0)]


class FakeWeather:
    def __init__(self, by_latitude=lambda lat: make_forecast()):
        self.by_latitude, self.asked = by_latitude, []

    def forecasts(self, points, start, hours):
        self.asked.append((points, start, hours))
        return [self.by_latitude(lat) for lat, _ in points]


NORTH, MIDDLE, SOUTH = (straight_route(320, bend=b) for b in (1.5, 0, -1.5))


def test_rb01_three_routes_ranked_by_the_weather_on_each():
    # 40 mph north of 40.3N: High by wind alone, Severe for a 42,000 lb load.
    weather = FakeWeather(lambda lat: make_forecast(wind=40 if lat > 40.3 else 10))
    plan = PlanTrip(FakeRouting([NORTH, MIDDLE, SOUTH]), weather)(REQUEST)
    assert len(plan.routes) == 3
    assert plan.routes[0].summary.miles_by_level[RiskLevel.SEVERE] > 100
    assert plan.recommendation.order == (1, 2, 0)
    assert plan.recommendation.verdict is Verdict.RECOMMENDED


def test_rb02_each_checkpoint_uses_its_own_arrival_time():
    # Dangerous wind only during the first two hours.
    weather = FakeWeather(lambda lat: make_forecast(wind=[60] * 3 + [5] * 77))
    report = PlanTrip(FakeRouting([MIDDLE]), weather)(REQUEST).routes[0]
    levels = {round(c.checkpoint.mile): c.assessment.level for c in report.checkpoints}
    assert levels[0] == levels[100] == RiskLevel.NO_TRAVEL
    assert levels[200] is RiskLevel.LOW


def test_rb12_missing_alternatives_are_provoked_without_duplicates():
    routing = FakeRouting([MIDDLE], extra=[MIDDLE, NORTH, SOUTH])
    plan = PlanTrip(routing, FakeWeather())(REQUEST)
    assert len(plan.routes) == 3
    assert len(routing.queries) == 4
    assert {q.via is not None for q in routing.queries[1:]} == {True, False}


def test_rb12_fewer_than_three_real_routes_is_reported_as_such():
    slow = replace(NORTH, seconds=tuple(s * 3 for s in NORTH.seconds))
    plan = PlanTrip(FakeRouting([MIDDLE], extra=[slow]), FakeWeather())(REQUEST)
    assert len(plan.routes) == 1


def test_rb06_heatmap_has_49_hours_over_the_corridor():
    weather = FakeWeather(lambda lat: make_forecast(wind=[5] * 24 + [60] * 56))
    heatmap = PlanTrip(FakeRouting([NORTH, MIDDLE, SOUTH]), weather)(REQUEST).heatmap
    assert len(heatmap.hours) == 49
    assert all(len(row) == len(heatmap.nodes) for row in heatmap.hours)
    assert heatmap.hours[0][0].level is RiskLevel.LOW
    assert heatmap.hours[48][0].level is RiskLevel.NO_TRAVEL


def test_locations_are_asked_once_and_within_the_provider_budget():
    weather = FakeWeather()
    long_trip = [straight_route(2800, bend=b) for b in (3, 0, -3)]
    PlanTrip(FakeRouting(long_trip), weather)(replace(REQUEST, interval_mi=10))
    ((points, _, hours),) = weather.asked
    assert len(points) == len(set(points)) <= 450
    assert hours >= 49


def test_partial_weather_leaves_unknown_checkpoints():
    weather = FakeWeather(lambda lat: None if lat > 40.3 else make_forecast())
    plan = PlanTrip(FakeRouting([NORTH, MIDDLE]), weather)(REQUEST)
    assert plan.routes[0].summary.unknown_mi > 100
    assert plan.recommendation.order[0] == 1


def test_provider_failures_reach_the_caller():
    class Down:
        def routes(self, query):
            raise ProviderUnavailable("TomTom")

    with pytest.raises(ProviderUnavailable):
        PlanTrip(Down(), FakeWeather())(REQUEST)
    with pytest.raises(NoRouteFound):
        PlanTrip(FakeRouting([]), FakeWeather())(REQUEST)


def test_comparing_the_three_intervals_stays_within_one_minute_of_quota():
    weather = FakeWeather()
    trip = [straight_route(1000, bend=b) for b in (1.5, 0, -1.5)]
    plan = PlanTrip(FakeRouting(trip), weather)
    for interval in (25, 10, 50):
        plan(replace(REQUEST, interval_mi=interval))
    # The forecast cache asks for each place once, so only distinct places count.
    assert len({p for points, _, _ in weather.asked for p in points}) < 600
