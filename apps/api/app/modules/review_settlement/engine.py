"""Exact arithmetic over frozen measurements, never displayed/rounded actuals."""

from fractions import Fraction
from typing import Any

from app.modules.performance.engine import money
from app.modules.settings.schemas import ScoringPolicy

ALGORITHM = "continuous-1"


def actual_of(item: dict[str, Any]) -> Fraction:
    numerator, denominator = item.get("exact_numerator"), item.get("exact_denominator")
    if not isinstance(numerator, str) or not isinstance(denominator, str):
        raise ValueError("Verified exact measurements are required")
    if len(numerator) > 120 or len(denominator) > 120:
        raise ValueError("Verified exact measurements are required")
    try:
        n, d = int(numerator), int(denominator)
    except (ValueError, TypeError) as exc:
        raise ValueError("Invalid exact measurement") from exc
    if n < 0 or d <= 0:
        raise ValueError("Invalid exact measurement")
    value = Fraction(n, d)
    if value >= 10**24:
        raise ValueError("Measurement out of range")
    return value


def score_goal(item: dict[str, Any], cap: Fraction | None) -> tuple[Fraction, dict[str, Any]]:
    actual = actual_of(item)
    target, weight = Fraction(str(item["target"])), Fraction(str(item["weight"]))
    if not 0 < target <= 10**12 or not 0 < weight <= 100:
        raise ValueError("Invalid target or weight")
    direction = item["direction"]
    if direction == "HIGHER_IS_BETTER":
        raw = actual / target * 100
    elif direction == "LOWER_IS_BETTER" and cap is not None:
        raw = target / actual * 100 if actual else cap
    else:
        raise ValueError("Invalid direction or missing finite cap")
    normalized = min(raw, cap) if cap is not None else raw
    contribution = normalized * weight / 100
    return contribution, {
        "goal_id": item["goal_id"],
        "raw_score": money(raw),
        "normalized_score": money(normalized),
        "weighted_score": money(contribution),
    }


def compute(
    items: list[dict[str, Any]], ratings: list[int], policy: dict[str, Any]
) -> dict[str, Any]:
    frozen = ScoringPolicy.model_validate(policy)
    if not 1 <= len(items) <= 100 or len({i["goal_id"] for i in items}) != len(items):
        raise ValueError("A complete unique goal allocation is required")
    if not 1 <= len(ratings) <= 100 or any(type(r) is not int or not 1 <= r <= 5 for r in ratings):
        raise ValueError("Valid submitted feedback is required")
    cap = None if frozen.kpi_cap is None else Fraction(frozen.kpi_cap)
    total, weights = Fraction(0), Fraction(0)
    lines = []
    for item in items:
        contribution, line = score_goal(item, cap)
        total += contribution
        weights += Fraction(str(item["weight"]))
        lines.append(line)
    if weights != 100:
        raise ValueError("Goal weights must total exactly 100")
    feedback = Fraction(sum(ratings), len(ratings)) * 20
    final = total * Fraction(frozen.kpi_weight) / 100
    final += feedback * Fraction(frozen.feedback_weight) / 100
    return {
        "algorithm": ALGORITHM,
        "kpi_score": money(total),
        "feedback_score": money(feedback),
        "final_score": money(final),
        "items": lines,
    }
