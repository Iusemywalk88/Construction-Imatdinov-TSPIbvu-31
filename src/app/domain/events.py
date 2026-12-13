from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.domain.courses import Course
from app.domain.enrollments import Enrollment
from app.domain.ports import Notifier
from app.domain.submissions import Submission
from app.domain.users import User


class SubmissionEventKind(StrEnum):
    RECEIVED = "received"
    GRADED = "graded"
    RETURNED = "returned"
    ENROLLED = "enrolled"


@dataclass(frozen=True, slots=True)
class SubmissionEvent:
    kind: SubmissionEventKind
    student: User
    course_title: str
    submission: Submission | None = None
    enrollment: Enrollment | None = None


class SubmissionObserver(Protocol):
    def handle(self, event: SubmissionEvent) -> None: ...


@dataclass(frozen=True, slots=True)
class NotificationObserver:
    notifier: Notifier

    def handle(self, event: SubmissionEvent) -> None:
        submission = event.submission
        if submission is None:
            if event.enrollment is not None:
                self.notifier.enrollment_created(
                    event.enrollment, event.student, event.course_title
                )
            return
        if event.kind is SubmissionEventKind.RECEIVED:
            self.notifier.submission_received(submission, event.student, event.course_title)
        elif event.kind is SubmissionEventKind.GRADED:
            self.notifier.submission_graded(submission, event.student, event.course_title)
        else:
            self.notifier.submission_returned(submission, event.student, event.course_title)


class AuditObserver:
    def __init__(self) -> None:
        self.events: list[SubmissionEvent] = []

    def handle(self, event: SubmissionEvent) -> None:
        self.events.append(event)


class SubmissionEventBus:
    def __init__(self, observers: list[SubmissionObserver]) -> None:
        self._observers = observers

    def attach(self, observer: SubmissionObserver) -> None:
        self._observers.append(observer)

    def publish(self, event: SubmissionEvent) -> None:
        for observer in self._observers:
            observer.handle(event)

    def submission_received(self, submission: Submission, student: User, course_title: str) -> None:
        self.publish(
            SubmissionEvent(
                kind=SubmissionEventKind.RECEIVED,
                student=student,
                course_title=course_title,
                submission=submission,
            )
        )

    def submission_graded(self, submission: Submission, student: User, course_title: str) -> None:
        self.publish(
            SubmissionEvent(
                kind=SubmissionEventKind.GRADED,
                student=student,
                course_title=course_title,
                submission=submission,
            )
        )

    def submission_returned(self, submission: Submission, student: User, course_title: str) -> None:
        self.publish(
            SubmissionEvent(
                kind=SubmissionEventKind.RETURNED,
                student=student,
                course_title=course_title,
                submission=submission,
            )
        )

    def enrollment_created(self, enrollment: Enrollment, student: User, course_title: str) -> None:
        self.publish(
            SubmissionEvent(
                kind=SubmissionEventKind.ENROLLED,
                student=student,
                course_title=course_title,
                enrollment=enrollment,
            )
        )


def course_title(course: Course) -> str:
    return course.title
