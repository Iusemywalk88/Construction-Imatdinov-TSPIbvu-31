from datetime import UTC, datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.domain.errors import DomainError
from app.domain.penalties import DailyPercentPenalty, NoPenalty
from app.domain.score_policy import ScoreRow
from app.domain.submissions import Submission, SubmissionStatus
from app.domain.users import Role, User
from app.domain.values import Email

MOMENT = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)
SECONDS_LIMIT = 10_000_000


@given(
    st.integers(min_value=0, max_value=SECONDS_LIMIT),
    st.integers(min_value=0, max_value=SECONDS_LIMIT),
)
def test_penalty_is_monotone_in_lateness(first: int, second: int) -> None:
    early, late = sorted((first, second))
    policy = DailyPercentPenalty(10)
    assert policy.penalty_percent(timedelta(seconds=early)) <= policy.penalty_percent(
        timedelta(seconds=late)
    )


@given(st.integers(min_value=0, max_value=SECONDS_LIMIT))
def test_penalty_stays_within_percent_bounds(seconds: int) -> None:
    percent = DailyPercentPenalty(10).penalty_percent(timedelta(seconds=seconds))
    assert 0 <= percent <= 100


@given(st.integers(min_value=0, max_value=SECONDS_LIMIT))
def test_no_penalty_policy_never_discounts(seconds: int) -> None:
    assert NoPenalty().penalty_percent(timedelta(seconds=seconds)) == 0


@given(
    st.integers(min_value=0, max_value=1000),
    st.integers(min_value=1, max_value=1000),
)
def test_grade_is_accepted_only_inside_range(score: int, maximum: int) -> None:
    submission = Submission(
        assignment_id=1,
        student_id=1,
        attempt_no=1,
        content="ответ",
        submitted_at=MOMENT,
        status=SubmissionStatus.UNDER_REVIEW,
    )
    reviewer = User(
        full_name="Мария Петрова",
        email=Email("teacher@example.com"),
        role=Role.TEACHER,
        password_hash="hash",
        id=7,
    )
    if score <= maximum:
        submission.grade(score, maximum, reviewer, MOMENT)
        assert submission.score == score
    else:
        try:
            submission.grade(score, maximum, reviewer, MOMENT)
        except DomainError:
            assert submission.status is SubmissionStatus.UNDER_REVIEW
        else:
            raise AssertionError("оценка вне диапазона должна быть отвергнута")


@given(st.integers(min_value=1, max_value=500), st.integers(min_value=0, max_value=100))
def test_penalized_score_never_exceeds_maximum(maximum: int, penalty: int) -> None:
    row = ScoreRow(student_id=1, score=maximum, max_score=maximum, penalty_percent=penalty)
    assert row.earned <= maximum
