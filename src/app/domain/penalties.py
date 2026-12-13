from dataclasses import dataclass
from datetime import timedelta
from math import ceil
from typing import Protocol

SECONDS_PER_DAY = 86_400
FULL_PENALTY_PERCENT = 100


class LatePenaltyPolicy(Protocol):
    def penalty_percent(self, late_by: timedelta) -> int: ...

    def accepts_late(self) -> bool: ...


def _late_days(late_by: timedelta) -> int:
    if late_by <= timedelta(0):
        return 0
    return ceil(late_by.total_seconds() / SECONDS_PER_DAY)


def _bounded(percent: int) -> int:
    return max(0, min(FULL_PENALTY_PERCENT, percent))


@dataclass(frozen=True, slots=True)
class NoPenalty:
    def penalty_percent(self, late_by: timedelta) -> int:
        return 0

    def accepts_late(self) -> bool:
        return True


@dataclass(frozen=True, slots=True)
class DailyPercentPenalty:
    percent_per_day: int = 10

    def __post_init__(self) -> None:
        if self.percent_per_day <= 0:
            raise ValueError("Процент штрафа за сутки должен быть положительным")

    def penalty_percent(self, late_by: timedelta) -> int:
        return _bounded(_late_days(late_by) * self.percent_per_day)

    def accepts_late(self) -> bool:
        return True


@dataclass(frozen=True, slots=True)
class RejectLateSubmission:
    def penalty_percent(self, late_by: timedelta) -> int:
        return 0

    def accepts_late(self) -> bool:
        return False
