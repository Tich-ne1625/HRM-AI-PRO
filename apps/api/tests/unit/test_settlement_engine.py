from fractions import Fraction

import pytest

from app.modules.review_settlement.engine import actual_of, compute


def goal(value="100", target="100", weight="100", **extra):
    actual = Fraction(value)
    return {
        "goal_id": "goal",
        "target": target,
        "weight": weight,
        "direction": "HIGHER_IS_BETTER",
        "exact_numerator": str(actual.numerator),
        "exact_denominator": str(actual.denominator),
        **extra,
    }


POLICY = {"kpi_weight": "70", "feedback_weight": "30", "kpi_cap": "100"}


def test_four_methods_golden_fixture():
    rows = [
        goal("105", weight="40", goal_id="sum"),
        goal("250/3", target="90", weight="30", goal_id="ratio"),
        goal("8", target="10", weight="20", goal_id="last", direction="LOWER_IS_BETTER"),
        goal("30", weight="10", goal_id="milestone"),
    ]
    result = compute(rows, [4, 5], POLICY)
    assert [result[k] for k in ("kpi_score", "feedback_score", "final_score")] == [
        "90.78",
        "90.00",
        "90.54",
    ]
    assert compute(list(reversed(rows)), [5, 4], POLICY)["final_score"] == result["final_score"]


def test_rounding_actual_early_changes_final_cent():
    policy = {**POLICY, "kpi_weight": "100", "feedback_weight": "0"}
    assert compute([goal("1/6", target="0.8")], [4], policy)["final_score"] == "20.83"
    assert compute([goal("0.1667", target="0.8")], [4], policy)["final_score"] == "20.84"


def test_lower_zero_and_no_cap():
    row = goal("0", direction="LOWER_IS_BETTER")
    assert compute([row], [4], POLICY)["kpi_score"] == "100.00"
    with pytest.raises(ValueError):
        compute([row], [4], {**POLICY, "kpi_cap": None})


@pytest.mark.parametrize(
    "values",
    [
        {"exact_numerator": None},
        {"exact_denominator": "0"},
        {"exact_numerator": "-1"},
        {"exact_numerator": "NaN"},
        {"exact_numerator": True},
        {"exact_numerator": "1" * 121},
        {"exact_denominator": "-1"},
        {"exact_numerator": str(10**24)},
    ],
)
def test_missing_invalid_exact_sources(values):
    with pytest.raises(ValueError):
        actual_of({**goal(), **values})


@pytest.mark.parametrize("ratings", [[], [True], [0], [6], ["4"], [4.0], [4] * 101])
def test_rating_validation(ratings):
    with pytest.raises(ValueError):
        compute([goal()], ratings, POLICY)


@pytest.mark.parametrize(
    "changes",
    [
        {"weight": "99.99"},
        {"weight": "0"},
        {"target": "0"},
        {"target": "1000000000001"},
        {"direction": "INVALID"},
    ],
)
def test_invalid_specifications(changes):
    with pytest.raises(ValueError):
        compute([goal(**changes)], [4], POLICY)


def test_overflow_rolls_out_as_error_not_clamp():
    with pytest.raises(ValueError, match="range"):
        compute([goal(str(10**23), target="0.0001")], [4], {**POLICY, "kpi_cap": None})


def test_duplicate_goal_is_not_a_complete_plan():
    with pytest.raises(ValueError):
        compute([goal(weight="50"), goal(weight="50")], [4], POLICY)
