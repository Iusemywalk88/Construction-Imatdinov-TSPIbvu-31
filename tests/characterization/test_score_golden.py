from datetime import UTC, datetime

import pytest

from app.domain.submissions import Submission

MOMENT = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)


def graded(score: int, penalty: int) -> Submission:
    return Submission(
        assignment_id=1,
        student_id=5,
        attempt_no=1,
        content="ответ",
        submitted_at=MOMENT,
        score=score,
        penalty_percent=penalty,
        max_score=10,
        course_id=3,
    )


@pytest.mark.parametrize(
    ("score", "penalty", "final"),
    [(10, 0, 10), (10, 10, 9), (10, 50, 5), (7, 50, 4), (0, 30, 0)],
)
def test_final_score_after_penalty(score: int, penalty: int, final: int) -> None:
    assert graded(score, penalty).final_score() == final


def test_ungraded_submission_has_zero_score() -> None:
    assert graded(0, 0).final_score() == 0


def test_score_row_earned_matches_final_score() -> None:
    assert graded(8, 25).score_row().earned == 6
