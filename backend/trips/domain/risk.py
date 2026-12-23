"""Weather risk rules from the assessment brief.

Boundary convention: a value that sits exactly on a threshold belongs to the higher
level, except the top rain and snow limits, which the brief writes as strictly
greater than (">1.00", ">3.0").
"""

from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


@dataclass(frozen=True, slots=True)
class Weather:
    wind_mph: float
    gust_mph: float | None
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True, slots=True)
class Scale:
    """Lower bounds of Moderate, High, Severe and No Travel."""

    name: str
    unit: str
    bounds: tuple[float, float, float, float]
    top_is_exclusive: bool

    def level(self, value: float) -> RiskLevel:
        moderate, high, severe, no_travel = self.bounds
        if value > no_travel or (value == no_travel and not self.top_is_exclusive):
            return RiskLevel.NO_TRAVEL
        if value >= severe:
            return RiskLevel.SEVERE
        if value >= high:
            return RiskLevel.HIGH
        if value >= moderate:
            return RiskLevel.MODERATE
        return RiskLevel.LOW

    def position_in_band(self, value: float) -> float:
        """How far the value is into its own band, from 0 to just under 1."""
        edges = (0.0, *self.bounds, self.bounds[-1] * 1.5)
        level = self.level(value)
        low, high = edges[level], edges[level + 1]
        return min(0.99, max(0.0, (value - low) / (high - low)))


WIND = Scale("Wind", "mph", (25, 35, 45, 55), top_is_exclusive=False)
RAIN = Scale("Rain", "in/hr", (0.10, 0.25, 0.50, 1.00), top_is_exclusive=True)
SNOW = Scale("Snow", "in/hr", (0.5, 1.0, 2.0, 3.0), top_is_exclusive=True)

SEVERE_WIND_LOAD_LIMIT_LB = 30_000
HIGH_WIND_LOAD_LIMIT_LB = 40_000


@dataclass(frozen=True, slots=True)
class Factor:
    level: RiskLevel
    intensity: float
    """Continuous 0-5 scale: the integer part is the level. Used to colour the heatmap."""


@dataclass(frozen=True, slots=True)
class Assessment:
    level: RiskLevel
    wind: Factor
    rain: Factor
    snow: Factor
    reason: str
    raised_by_load: bool

    @property
    def intensity(self) -> float:
        return max(self.wind.intensity, self.rain.intensity, self.snow.intensity)


def wind_level(wind_mph: float, load_lb: int) -> RiskLevel:
    level = WIND.level(wind_mph)
    if level is RiskLevel.SEVERE and load_lb > SEVERE_WIND_LOAD_LIMIT_LB:
        return RiskLevel.NO_TRAVEL
    if level is RiskLevel.HIGH and load_lb > HIGH_WIND_LOAD_LIMIT_LB:
        return RiskLevel.SEVERE
    return level


def assess(weather: Weather, load_lb: int) -> Assessment:
    """The checkpoint takes the worst of its three conditions."""
    base_wind = WIND.level(weather.wind_mph)
    loaded_wind = wind_level(weather.wind_mph, load_lb)
    wind = Factor(loaded_wind, loaded_wind + WIND.position_in_band(weather.wind_mph))
    rain = _factor(RAIN, weather.rain_in_hr)
    snow = _factor(SNOW, weather.snow_in_hr)

    level = max(wind.level, rain.level, snow.level)
    raised_by_load = loaded_wind > base_wind and level is loaded_wind

    causes = []
    if level is not RiskLevel.LOW:
        if wind.level is level:
            cause = f"Wind {weather.wind_mph:.1f} mph"
            if raised_by_load:
                cause += f" with a {load_lb:,} lb load"
            causes.append(cause)
        if rain.level is level:
            causes.append(f"Rain {weather.rain_in_hr:.2f} in/hr")
        if snow.level is level:
            causes.append(f"Snow {weather.snow_in_hr:.1f} in/hr")
    return Assessment(
        level=level,
        wind=wind,
        rain=rain,
        snow=snow,
        reason=" and ".join(causes) or "All conditions below the Moderate thresholds",
        raised_by_load=raised_by_load,
    )


def _factor(scale: Scale, value: float) -> Factor:
    level = scale.level(value)
    return Factor(level, level + scale.position_in_band(value))
