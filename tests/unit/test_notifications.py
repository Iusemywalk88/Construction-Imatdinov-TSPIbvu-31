from datetime import UTC, datetime

from app.adapters.notifications import RecordingNotifier, RetryingNotifier
from app.domain.enrollments import Enrollment
from app.domain.submissions import Submission
from app.domain.users import Role, User
from app.domain.values import Email

MOMENT = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)


class BrokenNotifier:
    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    def _attempt(self) -> None:
        self.calls += 1
        if self.calls <= self.failures:
            raise ConnectionError("почтовый сервер недоступен")

    def submission_received(self, submission: Submission, student: User, course_title: str) -> None:
        self._attempt()

    def submission_graded(self, submission: Submission, student: User, course_title: str) -> None:
        self._attempt()

    def submission_returned(self, submission: Submission, student: User, course_title: str) -> None:
        self._attempt()

    def enrollment_created(self, enrollment: Enrollment, student: User, course_title: str) -> None:
        self._attempt()


def user() -> User:
    return User(
        full_name="Иван Иванов",
        email=Email("student@example.com"),
        role=Role.STUDENT,
        password_hash="hash",
        id=5,
    )


def submission() -> Submission:
    return Submission(
        assignment_id=1,
        student_id=5,
        attempt_no=1,
        content="ответ",
        submitted_at=MOMENT,
        max_score=10,
        course_id=3,
        id=11,
    )


def enrollment() -> Enrollment:
    return Enrollment(course_id=3, student_id=5, enrolled_at=MOMENT, id=2)


def test_retrying_notifier_delivers_after_failures() -> None:
    inner = BrokenNotifier(failures=2)
    RetryingNotifier(inner, attempts=3).submission_graded(submission(), user(), "Курс")
    assert inner.calls == 3


def test_retrying_notifier_stops_after_limit() -> None:
    inner = BrokenNotifier(failures=5)
    RetryingNotifier(inner, attempts=3).submission_returned(submission(), user(), "Курс")
    assert inner.calls == 3


def test_retrying_notifier_forwards_enrollment() -> None:
    inner = RecordingNotifier()
    RetryingNotifier(inner).enrollment_created(enrollment(), user(), "Курс")
    assert inner.messages == ["student@example.com записан на курс Курс"]


def test_recording_notifier_keeps_messages() -> None:
    recorder = RecordingNotifier()
    recorder.submission_received(submission(), user(), "Курс")
    recorder.submission_graded(submission(), user(), "Курс")
    recorder.submission_returned(submission(), user(), "Курс")
    assert len(recorder.messages) == 3
    assert "оценено на None" in recorder.messages[1]
