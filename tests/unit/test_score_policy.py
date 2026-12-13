import pytest

from app.domain.score_policy import AverageScorePolicy, ScoreRow, WeightedScorePolicy


def rows() -> list[ScoreRow]:
    return [
        ScoreRow(student_id=1, score=8, max_score=10, penalty_percent=0),
        ScoreRow(student_id=1, score=12, max_score=20, penalty_percent=0),
    ]


def test_weighted_policy_uses_maximum_scores() -> None:
    assert WeightedScorePolicy().overall(rows()) == 66.7


def test_weighted_policy_without_rows_is_zero() -> None:
    assert WeightedScorePolicy().overall([]) == 0.0


def test_weighted_policy_counts_penalty() -> None:
    penalized = [ScoreRow(student_id=1, score=10, max_score=10, penalty_percent=30)]
    assert WeightedScorePolicy().overall(penalized) == 70.0


def test_average_policy_ignores_empty_assignments() -> None:
    mixed = [
        ScoreRow(student_id=1, score=5, max_score=10, penalty_percent=0),
        ScoreRow(student_id=1, score=0, max_score=0, penalty_percent=0),
    ]
    assert AverageScorePolicy().overall(mixed) == 50.0


def test_average_policy_divides_by_row_count() -> None:
    assert AverageScorePolicy().overall(rows()) == 70.0


def test_average_policy_without_scores_is_zero() -> None:
    assert AverageScorePolicy().overall([]) == 0.0


@pytest.mark.parametrize(("score", "expected"), [(10, 10), (0, 0)])
def test_score_row_earned_boundaries(score: int, expected: int) -> None:
    assert ScoreRow(student_id=1, score=score, max_score=10, penalty_percent=0).earned == expected


def test_score_row_percent_of_empty_maximum_is_zero() -> None:
    assert ScoreRow(student_id=1, score=0, max_score=0, penalty_percent=0).percent == 0.0
