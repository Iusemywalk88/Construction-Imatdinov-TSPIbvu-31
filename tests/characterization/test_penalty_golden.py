from datetime import timedelta

import pytest

from app.domain.penalties import DailyPercentPenalty, NoPenalty, RejectLateSubmission


@pytest.mark.parametrize(
    ("hours", "percent"),
    [(0, 0), (1, 10), (24, 10), (25, 20), (72, 30), (720, 100)],
)
def test_daily_penalty_percent_by_hours(hours: int, percent: int) -> None:
    assert DailyPercentPenalty(10).penalty_percent(timedelta(hours=hours)) == percent


@pytest.mark.parametrize("hours", [-1, 0, 5, 100])
def test_no_penalty_policy_is_flat(hours: int) -> None:
    assert NoPenalty().penalty_percent(timedelta(hours=hours)) == 0


@pytest.mark.parametrize("hours", [0, 1, 100])
def test_rejecting_policy_never_discounts(hours: int) -> None:
    assert RejectLateSubmission().penalty_percent(timedelta(hours=hours)) == 0
