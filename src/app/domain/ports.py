from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.domain.courses import Assignment, Course
from app.domain.enrollments import Enrollment
from app.domain.submissions import Review, Submission
from app.domain.users import User


@dataclass(frozen=True, slots=True)
class Page[Item]:
    items: list[Item]
    total: int
    limit: int
    offset: int

    @property
    def has_more(self) -> bool:
        return self.offset + len(self.items) < self.total


@dataclass(frozen=True, slots=True)
class CursorPage[Item]:
    items: list[Item]
    next_cursor: int | None
    limit: int


class Clock(Protocol):
    def now(self) -> datetime: ...


class Notifier(Protocol):
    def submission_received(
        self, submission: Submission, student: User, course_title: str
    ) -> None: ...

    def submission_graded(
        self, submission: Submission, student: User, course_title: str
    ) -> None: ...

    def submission_returned(
        self, submission: Submission, student: User, course_title: str
    ) -> None: ...

    def enrollment_created(
        self, enrollment: Enrollment, student: User, course_title: str
    ) -> None: ...


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...

    def verify(self, password_hash: str, password: str) -> bool: ...


class AccessTokens(Protocol):
    def issue(self, user: User) -> str: ...

    def subject(self, token: str) -> int | None: ...


class UserRepository(Protocol):
    def add(self, user: User) -> User: ...

    def get(self, user_id: int) -> User | None: ...

    def find_by_email(self, email: str) -> User | None: ...

    def page(self, *, limit: int, offset: int) -> Page[User]: ...


class CourseRepository(Protocol):
    def add(self, course: Course) -> Course: ...

    def save(self, course: Course) -> Course: ...

    def get(self, course_id: int) -> Course | None: ...

    def find_assignment(self, assignment_id: int) -> Assignment | None: ...

    def page(self, *, limit: int, offset: int, teacher_id: int | None = None) -> Page[Course]: ...


class EnrollmentRepository(Protocol):
    def add(self, enrollment: Enrollment) -> Enrollment: ...

    def get(self, enrollment_id: int) -> Enrollment | None: ...

    def find(self, course_id: int, student_id: int) -> Enrollment | None: ...

    def count_for_course(self, course_id: int) -> int: ...

    def page(
        self, *, limit: int, offset: int, student_id: int | None = None
    ) -> Page[Enrollment]: ...


class SubmissionRepository(Protocol):
    def add(self, submission: Submission) -> Submission: ...

    def save(self, submission: Submission) -> Submission: ...

    def get(self, submission_id: int) -> Submission | None: ...

    def count_attempts(self, assignment_id: int, student_id: int) -> int: ...

    def for_course(self, course_id: int) -> list[Submission]: ...

    def page(
        self,
        *,
        limit: int,
        offset: int,
        assignment_id: int | None = None,
        student_id: int | None = None,
    ) -> Page[Submission]: ...

    def page_by_course(
        self, course_id: int, *, limit: int, after_id: int | None
    ) -> CursorPage[Submission]: ...


class ReviewRepository(Protocol):
    def add(self, review: Review) -> Review: ...

    def by_submission(self, submission_id: int) -> list[Review]: ...
