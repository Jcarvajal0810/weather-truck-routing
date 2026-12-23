"""Route recommendation: an explicit, ordered comparison instead of a blended score."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from .risk import RiskLevel


@dataclass(frozen=True, slots=True)
class RouteSummary:
    miles_by_level: dict[RiskLevel, float]
    unknown_mi: float
    average_risk: float | None
    duration_s: float

    @property
    def distance_mi(self) -> float:
        return sum(self.miles_by_level.values()) + self.unknown_mi


class Verdict(StrEnum):
    RECOMMENDED = "recommended"
    DO_NOT_TRAVEL = "do_not_travel"
    INSUFFICIENT_DATA = "insufficient_data"


@dataclass(frozen=True, slots=True)
class Recommendation:
    verdict: Verdict
    order: tuple[int, ...]
    """Route indices from best to worst."""
    reason: str


def summarize(
    stretches: Sequence[tuple[float, RiskLevel | None]], duration_s: float
) -> RouteSummary:
    """`stretches` pairs the miles a checkpoint covers with its level (None = no forecast)."""
    miles = dict.fromkeys(RiskLevel, 0.0)
    unknown = 0.0
    for covered, level in stretches:
        if level is None:
            unknown += covered
        else:
            miles[level] += covered
    known = sum(miles.values())
    average = sum(level * mi for level, mi in miles.items()) / known if known else None
    return RouteSummary(miles, unknown, average, duration_s)


def recommend(summaries: Sequence[RouteSummary]) -> Recommendation:
    keys = [_sort_key(s) for s in summaries]
    order = tuple(sorted(range(len(summaries)), key=keys.__getitem__))
    best = summaries[order[0]]

    if best.unknown_mi > best.distance_mi / 2:
        return Recommendation(
            Verdict.INSUFFICIENT_DATA,
            order,
            "There is no forecast for most of this trip, so no route can be called safe.",
        )
    if best.miles_by_level[RiskLevel.NO_TRAVEL] > 0:
        return Recommendation(
            Verdict.DO_NOT_TRAVEL,
            order,
            "Every route crosses No Travel conditions at the time the truck would be there. "
            "Try another departure time.",
        )
    return Recommendation(Verdict.RECOMMENDED, order, _explain(summaries, order))


def _sort_key(s: RouteSummary) -> tuple[float, ...]:
    """The brief's four criteria, preceded by No Travel miles.

    Miles without a forecast count as Severe here: missing data must never make a route
    look safer than one we could check. Rounding keeps float noise from deciding a tie.
    """
    return (
        round(s.miles_by_level[RiskLevel.NO_TRAVEL], 1),
        round(s.miles_by_level[RiskLevel.SEVERE] + s.unknown_mi, 1),
        round(s.miles_by_level[RiskLevel.HIGH], 1),
        round(s.average_risk or 0.0, 2),
        round(s.duration_s),
    )


def _explain(summaries: Sequence[RouteSummary], order: Sequence[int]) -> str:
    if len(order) == 1:
        return "This is the only route available."
    best, second = (_sort_key(summaries[i]) for i in order[:2])
    decided_by = next((i for i, (a, b) in enumerate(zip(best, second, strict=True)) if a != b), 4)
    a, b = best[decided_by], second[decided_by]
    match decided_by:
        case 0:
            return f"It avoids the {b:.0f} No Travel miles on the next best route."
        case 1:
            label = "Severe or unchecked" if summaries[order[1]].unknown_mi else "Severe"
            return f"Fewest {label} miles: {a:.0f}, against {b:.0f} on the next best route."
        case 2:
            return (
                f"Severe miles are tied, and it has the fewest High miles: {a:.0f}, "
                f"against {b:.0f} on the next best route."
            )
        case 3:
            return (
                "Severe and High miles are tied, and it has the lowest average risk: "
                f"{a:.2f}, against {b:.2f} on the next best route."
            )
        case _:
            saved = round((b - a) / 60)
            if saved < 1:
                return "Risk and travel time are practically the same as the next best route."
            return f"Weather risk is tied across the top routes, and it is {saved} min faster."
