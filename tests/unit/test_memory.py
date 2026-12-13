from datetime import UTC, datetime

import pytest

from app.adapters.memory import (
    InMemoryCourseRepository,
    InMemoryEnrollmentRepository,
    InMemoryReviewRepository,
    InMemorySubmissionRepository,
    InMemoryUserRepository,
)
from app.domain.course_builder import AssignmentDraft, CourseDraft, LessonDraft, build_course
from app.domain.courses import Course, CourseStatus
from app.domain.enrollments import Enrollment
from app.domain.errors import ConflictError
from app.domain.submissions import Review, Submission
from app.domain.users import Role, User
from app.domain.values import Email

MOMENT = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)
DEADLINE = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)


def new_course() -> Course:
    return build_course(
        CourseDraft(
            title="Основы Python",
            teacher_id=7,
            lessons=(
                LessonDraft(
                    title="Введение",
                    assignment=AssignmentDraft(
                        title="Эссе", deadline=DEADLINE, max_score=10, max_attempts=3
                    ),
                ),
            ),
        )
    )


def user(identifier: str = "student@example.com") -> User:
    return User(
        full_name="Иван Иванов",
        email=Email(identifier),
        role=Role.STUDENT,
        password_hash="hash",
    )


def test_user_repository_assigns_sequential_ids() -> None:
    repository = InMemoryUserRepository()
    first = repository.add(user("a@example.com"))
    second = repository.add(user("b@example.com"))
    assert (first.id, second.id) == (1, 2)


def test_user_repository_rejects_duplicate_email() -> None:
    repository = InMemoryUserRepository()
    repository.add(user())
    with pytest.raises(ConflictError):
        repository.add(user("STUDENT@example.com"))


def test_user_repository_finds_by_normalized_email() -> None:
    repository = InMemoryUserRepository()
    created = repository.add(user())
    assert repository.find_by_email(" Student@Example.com ") == created


def test_course_repository_numbers_lessons_and_assignments() -> None:
    repository = InMemoryCourseRepository()
    course = repository.add(new_course())
    assignment = course.lessons[0].assignment
    assert assignment is not None
    assert (course.id, course.lessons[0].id, assignment.id) == (1, 1, 1)
    assert assignment.course_id == 1


def test_course_repository_finds_assignment_by_id() -> None:
    repository = InMemoryCourseRepository()
    course = repository.add(new_course())
    found = repository.find_assignment(1)
    assert found is not None
    assert found.title == "Эссе"
    assert found.lesson_id == course.lessons[0].id


def test_course_repository_filters_by_teacher() -> None:
    repository = InMemoryCourseRepository()
    repository.add(new_course())
    page = repository.page(limit=10, offset=0, teacher_id=99)
    assert page.total == 0
    assert page.items == []


def test_course_repository_keeps_published_status() -> None:
    repository = InMemoryCourseRepository()
    course = repository.add(new_course())
    course.publish(MOMENT)
    saved = repository.save(course)
    assert saved.status is CourseStatus.PUBLISHED
    assert repository.get(course.id or 0) == saved


def test_enrollment_repository_counts_and_finds() -> None:
    repository = InMemoryEnrollmentRepository()
    repository.add(Enrollment(course_id=1, student_id=5, enrolled_at=MOMENT))
    assert repository.count_for_course(1) == 1
    assert repository.find(1, 5) is not None
    assert repository.find(1, 6) is None
    assert repository.get(1) is not None


def test_enrollment_repository_rejects_duplicate() -> None:
    repository = InMemoryEnrollmentRepository()
    repository.add(Enrollment(course_id=1, student_id=5, enrolled_at=MOMENT))
    with pytest.raises(ConflictError):
        repository.add(Enrollment(course_id=1, student_id=5, enrolled_at=MOMENT))


def submission(attempt_no: int = 1, course_id: int = 1) -> Submission:
    return Submission(
        assignment_id=1,
        student_id=5,
        attempt_no=attempt_no,
        content="ответ",
        submitted_at=MOMENT,
        max_score=10,
        course_id=course_id,
    )


def test_submission_repository_counts_attempts() -> None:
    repository = InMemorySubmissionRepository()
    repository.add(submission(1))
    repository.add(submission(2))
    assert repository.count_attempts(1, 5) == 2
    assert repository.count_attempts(1, 6) == 0


def test_submission_repository_rejects_repeated_attempt_number() -> None:
    repository = InMemorySubmissionRepository()
    repository.add(submission(1))
    with pytest.raises(ConflictError):
        repository.add(submission(1))


def test_submission_repository_pages_by_assignment() -> None:
    repository = InMemorySubmissionRepository()
    repository.add(submission(1))
    repository.add(submission(2, course_id=2))
    page = repository.page(limit=10, offset=0, assignment_id=1)
    assert page.total == 2
    assert repository.for_course(1) == [repository.get(1)]


def test_submission_repository_returns_cursor_page() -> None:
    repository = InMemorySubmissionRepository()
    for attempt in range(1, 4):
        repository.add(submission(attempt))
    first = repository.page_by_course(1, limit=2, after_id=None)
    assert [item.attempt_no for item in first.items] == [1, 2]
    assert first.next_cursor == 2
    second = repository.page_by_course(1, limit=2, after_id=first.next_cursor)
    assert [item.attempt_no for item in second.items] == [3]
    assert second.next_cursor is None


def test_submission_repository_saves_graded_state() -> None:
    repository = InMemorySubmissionRepository()
    stored = repository.add(submission(1))
    stored.penalty_percent = 10
    saved = repository.save(stored)
    assert repository.get(1) == saved
    assert saved.penalty_percent == 10


def test_review_repository_keeps_reviews_per_submission() -> None:
    repository = InMemoryReviewRepository()
    review = Review(
        submission_id=1, reviewer_id=7, course_id=3, score=5, comment="ok", created_at=MOMENT
    )
    stored = repository.add(review)
    assert stored.id == 1
    assert repository.by_submission(1) == [stored]
    assert repository.by_submission(2) == []
