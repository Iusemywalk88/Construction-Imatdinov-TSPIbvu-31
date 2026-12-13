from datetime import UTC, datetime, timedelta

import pytest

from app.domain.errors import ConflictError, DomainError, ForbiddenError
from app.domain.penalties import (
    DailyPercentPenalty,
    LatePenaltyPolicy,
    NoPenalty,
    RejectLateSubmission,
)
from app.domain.submissions import Review, Submission, SubmissionStatus
from app.domain.users import Role, User
from app.domain.values import Email

MOMENT = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)


def reviewer(identifier: int = 7) -> User:
    return User(
        full_name="Мария Петрова",
        email=Email("teacher@example.com"),
        role=Role.TEACHER,
        password_hash="hash",
        id=identifier,
    )


def make_submission(
    *,
    content: str = "Мой ответ",
    status: SubmissionStatus = SubmissionStatus.SUBMITTED,
    score: int | None = None,
    penalty_percent: int = 0,
) -> Submission:
    return Submission(
        assignment_id=1,
        student_id=5,
        attempt_no=1,
        content=content,
        submitted_at=MOMENT,
        status=status,
        score=score,
        penalty_percent=penalty_percent,
        max_score=10,
        course_id=3,
    )


def test_blank_content_is_rejected() -> None:
    with pytest.raises(DomainError, match="не может быть пустым"):
        make_submission(content="   ")


def test_content_is_trimmed() -> None:
    assert make_submission(content="  ответ  ").content == "ответ"


def test_review_moves_submission_to_under_review() -> None:
    item = make_submission()
    item.start_review(reviewer())
    assert item.status is SubmissionStatus.UNDER_REVIEW
    assert item.reviewer_id == 7


def test_student_cannot_review_own_solution() -> None:
    own = User(
        full_name="Иван Иванов",
        email=Email("student@example.com"),
        role=Role.STUDENT,
        password_hash="hash",
        id=5,
    )
    with pytest.raises(ForbiddenError, match="собственное"):
        make_submission().start_review(own)


def test_graded_submission_cannot_be_taken_again() -> None:
    item = make_submission(status=SubmissionStatus.GRADED)
    with pytest.raises(ConflictError):
        item.start_review(reviewer())


@pytest.mark.parametrize(("score", "allowed"), [(0, True), (10, True), (11, False), (-1, False)])
def test_grade_stays_within_bounds(score: int, allowed: bool) -> None:
    item = make_submission(status=SubmissionStatus.UNDER_REVIEW)
    if allowed:
        item.grade(score, 10, reviewer(), MOMENT)
        assert item.score == score
    else:
        with pytest.raises(DomainError, match="вне диапазона"):
            item.grade(score, 10, reviewer(), MOMENT)


def test_graded_status_is_final() -> None:
    item = make_submission(status=SubmissionStatus.UNDER_REVIEW)
    item.grade(8, 10, reviewer(), MOMENT)
    with pytest.raises(ConflictError):
        item.return_for_revision("Переделайте", reviewer(), MOMENT)


def test_return_requires_comment() -> None:
    item = make_submission(status=SubmissionStatus.UNDER_REVIEW)
    with pytest.raises(DomainError, match="комментария"):
        item.return_for_revision("   ", reviewer(), MOMENT)


def test_returned_submission_keeps_feedback() -> None:
    item = make_submission(status=SubmissionStatus.UNDER_REVIEW)
    item.return_for_revision("Добавьте примеры", reviewer(), MOMENT)
    assert item.status is SubmissionStatus.RETURNED
    assert item.feedback == "Добавьте примеры"


@pytest.mark.parametrize(
    ("score", "penalty", "expected"),
    [(10, 0, 10), (10, 10, 9), (10, 30, 7), (7, 50, 4), (0, 20, 0)],
)
def test_final_score_applies_penalty(score: int, penalty: int, expected: int) -> None:
    item = make_submission(score=score, penalty_percent=penalty)
    assert item.final_score() == expected


def test_final_score_of_ungraded_submission_is_zero() -> None:
    assert make_submission().final_score() == 0


def test_score_row_matches_submission_fields() -> None:
    row = make_submission(score=6, penalty_percent=10).score_row()
    assert (row.student_id, row.score, row.max_score, row.earned) == (5, 6, 10, 5)


def test_review_rejects_naive_moment() -> None:
    with pytest.raises(DomainError):
        Review(
            submission_id=1,
            reviewer_id=7,
            course_id=3,
            score=5,
            comment="",
            created_at=datetime(2026, 9, 10),
        )


@pytest.mark.parametrize(
    ("policy", "late_delta", "percent"),
    [
        (NoPenalty(), timedelta(hours=200), 0),
        (DailyPercentPenalty(10), timedelta(0), 0),
        (DailyPercentPenalty(10), timedelta(seconds=1), 10),
        (DailyPercentPenalty(10), timedelta(hours=25), 20),
        (DailyPercentPenalty(10), timedelta(days=30), 100),
        (DailyPercentPenalty(5), timedelta(days=2), 10),
        (RejectLateSubmission(), timedelta(hours=5), 0),
    ],
)
def test_penalty_policies(policy: LatePenaltyPolicy, late_delta: timedelta, percent: int) -> None:
    assert policy.penalty_percent(late_delta) == percent


@pytest.mark.parametrize(
    ("policy", "expected"),
    [(NoPenalty(), True), (DailyPercentPenalty(10), True), (RejectLateSubmission(), False)],
)
def test_policy_declares_late_acceptance(policy: LatePenaltyPolicy, expected: bool) -> None:
    assert policy.accepts_late() is expected


@pytest.mark.parametrize("percent", [0, -5])
def test_daily_penalty_rejects_non_positive_rate(percent: int) -> None:
    with pytest.raises(ValueError, match="положительным"):
        DailyPercentPenalty(percent)


def test_daily_penalty_accepts_single_percent() -> None:
    assert DailyPercentPenalty(1).penalty_percent(timedelta(days=2)) == 2
