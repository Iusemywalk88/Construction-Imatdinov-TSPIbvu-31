from datetime import UTC, datetime

from app.adapters.notifications import RecordingNotifier
from app.domain.enrollments import Enrollment
from app.domain.events import (
    AuditObserver,
    NotificationObserver,
    SubmissionEventBus,
    SubmissionEventKind,
)
from app.domain.submissions import Submission
from app.domain.users import Role, User
from app.domain.values import Email

MOMENT = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)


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


def test_bus_notifies_every_observer() -> None:
    recorder = RecordingNotifier()
    audit = AuditObserver()
    bus = SubmissionEventBus([NotificationObserver(recorder), audit])
    bus.submission_graded(submission(), user(), "Курс")
    assert recorder.messages == ["решение 11 оценено на None для student@example.com"]
    assert [event.kind for event in audit.events] == [SubmissionEventKind.GRADED]


def test_bus_reports_enrollment_event() -> None:
    audit = AuditObserver()
    bus = SubmissionEventBus([audit])
    bus.enrollment_created(
        Enrollment(course_id=3, student_id=5, enrolled_at=MOMENT), user(), "Курс"
    )
    assert audit.events[0].enrollment is not None
    assert audit.events[0].submission is None


def test_audit_observer_collects_received_and_returned() -> None:
    audit = AuditObserver()
    bus = SubmissionEventBus([audit])
    bus.submission_received(submission(), user(), "Курс")
    bus.submission_returned(submission(), user(), "Курс")
    assert [event.kind for event in audit.events] == [
        SubmissionEventKind.RECEIVED,
        SubmissionEventKind.RETURNED,
    ]


def test_attach_adds_observer_after_creation() -> None:
    audit = AuditObserver()
    bus = SubmissionEventBus([])
    bus.attach(audit)
    bus.submission_received(submission(), user(), "Курс")
    assert len(audit.events) == 1
