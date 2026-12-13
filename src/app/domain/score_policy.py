from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

SCORE_PRECISION = 1
PERCENT_SCALE = 100


@dataclass(frozen=True, slots=True)
class ScoreRow:
    student_id: int
    score: int
    max_score: int
    penalty_percent: int

    @property
    def earned(self) -> int:
        return round(self.score * (PERCENT_SCALE - self.penalty_percent) / PERCENT_SCALE)

    @property
    def percent(self) -> float:
        if self.max_score <= 0:
            return 0.0
        return self.earned * PERCENT_SCALE / self.max_score


class CourseScorePolicy(Protocol):
    def overall(self, rows: Sequence[ScoreRow]) -> float: ...


@dataclass(frozen=True, slots=True)
class WeightedScorePolicy:
    def overall(self, rows: Sequence[ScoreRow]) -> float:
        total_max = sum(row.max_score for row in rows)
        if total_max <= 0:
            return 0.0
        earned = sum(row.earned for row in rows)
        return round(earned * PERCENT_SCALE / total_max, SCORE_PRECISION)


@dataclass(frozen=True, slots=True)
class AverageScorePolicy:
    def overall(self, rows: Sequence[ScoreRow]) -> float:
        scored = [row for row in rows if row.max_score > 0]
        if not scored:
            return 0.0
        total = sum(row.percent for row in scored)
        return round(total / len(scored), SCORE_PRECISION)
