import pytest

from trips.domain.risk import RAIN, SNOW, WIND, RiskLevel, Weather, assess, wind_level

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = RiskLevel


@pytest.mark.parametrize(
    ("scale", "value", "expected"),
    [
        (WIND, 0, LOW), (WIND, 24.9, LOW), (WIND, 25, MODERATE), (WIND, 34.9, MODERATE),
        (WIND, 35, HIGH), (WIND, 44.9, HIGH), (WIND, 45, SEVERE), (WIND, 54.9, SEVERE),
        (WIND, 55, NO_TRAVEL), (WIND, 90, NO_TRAVEL),
        (RAIN, 0.09, LOW), (RAIN, 0.10, MODERATE), (RAIN, 0.25, HIGH), (RAIN, 0.50, SEVERE),
        (RAIN, 1.00, SEVERE), (RAIN, 1.01, NO_TRAVEL),
        (SNOW, 0.49, LOW), (SNOW, 0.5, MODERATE), (SNOW, 1.0, HIGH), (SNOW, 2.0, SEVERE),
        (SNOW, 3.0, SEVERE), (SNOW, 3.01, NO_TRAVEL),
    ],
)  # fmt: skip
def test_rb08_thresholds(scale, value, expected):
    assert scale.level(value) is expected


@pytest.mark.parametrize(
    ("wind", "load", "expected"),
    [
        (55, 0, NO_TRAVEL),
        (50, 30_000, SEVERE),
        (50, 30_001, NO_TRAVEL),
        (40, 40_000, HIGH),
        (40, 40_001, SEVERE),
        (34.9, 80_000, MODERATE),
        (45, 40_001, NO_TRAVEL),
    ],
)
def test_rb04_load_rules(wind, load, expected):
    assert wind_level(wind, load) is expected


def test_rb03_worst_condition_wins():
    result = assess(Weather(wind_mph=30, gust_mph=70, rain_in_hr=0.6, snow_in_hr=0), 10_000)
    assert result.level is SEVERE
    assert result.reason == "Rain 0.60 in/hr"
    assert not result.raised_by_load


def test_rb09_gusts_do_not_change_the_level():
    assert assess(Weather(10, 80, 0, 0), 45_000).level is LOW


def test_reason_mentions_the_load_only_when_it_raised_the_level():
    raised = assess(Weather(40, None, 0, 0), 42_000)
    assert raised.raised_by_load
    assert raised.reason == "Wind 40.0 mph with a 42,000 lb load"
    # Load moves wind to Severe, but rain already is No Travel: the load is not the cause.
    assert not assess(Weather(40, None, 1.5, 0), 42_000).raised_by_load


@pytest.mark.parametrize("wind", [0, 24.99, 25, 40, 54.99, 55, 200])
@pytest.mark.parametrize("load", [1_000, 45_000])
def test_intensity_never_leaves_the_band_of_its_level(wind, load):
    result = assess(Weather(wind, None, 0, 0), load)
    assert int(result.intensity) == result.level
