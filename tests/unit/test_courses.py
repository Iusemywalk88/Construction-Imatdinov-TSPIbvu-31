from datetime import UTC, datetime

import pytest

from app.domain.courses import Assignment, Course, CourseStatus, Lesson
from app.domain.errors import ConflictError, DomainError, ForbiddenError
from app.domain.penalties import NoPenalty, RejectLateSubmission
from app.domain.users import Role, User
from app.domain.values import Email

MOMENT = datetime(2026, 9, 1, 9, 0, tzinfo=UTC)
DEADLINE = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)


def assignment(max_attempts: int = 3) -> Assignment:
    return Assignment(title="Эссе", deadline=DEADLINE, max_score=10, max_attempts=max_attempts)


def course(*, status: CourseStatus = CourseStatus.DRAFT, capacity: int = 2) -> Course:
    lessons = [Lesson(title="Введение", position=1, assignment=assignment())]
    return Course(
        title="Основы Python", teacher_id=7, capacity=capacity, status=status, lessons=lessons
    )


def student(identifier: int = 1) -> User:
    return User(
        full_name="Иван Иванов",
        email=Email("student@example.com"),
        role=Role.STUDENT,
        password_hash="hash",
        id=identifier,
    )


def teacher(identifier: int = 7) -> User:
    return User(
        full_name="Мария Петрова",
        email=Email("teacher@example.com"),
        role=Role.TEACHER,
        password_hash="hash",
        id=identifier,
    )


def test_publish_requires_lesson_with_assignment() -> None:
    empty = Course(title="Пустой курс", teacher_id=7, lessons=[Lesson(title="Урок", position=1)])
    with pytest.raises(ConflictError, match="без урока с заданием"):
        empty.publish(MOMENT)


def test_publish_records_publication_moment() -> None:
    item = course()
    item.publish(MOMENT)
    assert item.status is CourseStatus.PUBLISHED
    assert item.published_at == MOMENT


def test_second_publication_is_rejected() -> None:
    item = course(status=CourseStatus.PUBLISHED)
    with pytest.raises(ConflictError, match="уже опубликован"):
        item.publish(MOMENT)


def test_archived_course_is_not_published_again() -> None:
    item = course(status=CourseStatus.ARCHIVED)
    with pytest.raises(ConflictError, match="снят с публикации"):
        item.publish(MOMENT)


def test_draft_course_rejects_enrollment() -> None:
    item = course()
    item.id = 3
    with pytest.raises(ConflictError, match="не опубликован"):
        item.enroll(student(), enrolled_count=0, already_enrolled=False, at=MOMENT)


def test_full_course_rejects_enrollment() -> None:
    item = course(status=CourseStatus.PUBLISHED, capacity=2)
    item.id = 3
    with pytest.raises(ConflictError, match="нет свободных мест"):
        item.enroll(student(), enrolled_count=2, already_enrolled=False, at=MOMENT)


def test_repeated_enrollment_is_rejected() -> None:
    item = course(status=CourseStatus.PUBLISHED)
    item.id = 3
    with pytest.raises(ConflictError, match="уже записан"):
        item.enroll(student(), enrolled_count=1, already_enrolled=True, at=MOMENT)


def test_only_students_enroll() -> None:
    item = course(status=CourseStatus.PUBLISHED)
    item.id = 3
    with pytest.raises(ForbiddenError):
        item.enroll(teacher(), enrolled_count=0, already_enrolled=False, at=MOMENT)


def test_enrollment_keeps_course_and_student() -> None:
    item = course(status=CourseStatus.PUBLISHED)
    item.id = 3
    enrollment = item.enroll(student(5), enrolled_count=1, already_enrolled=False, at=MOMENT)
    assert (enrollment.course_id, enrollment.student_id) == (3, 5)
    assert enrollment.enrolled_at == MOMENT


def test_alien_teacher_cannot_manage_course() -> None:
    with pytest.raises(ForbiddenError):
        course().require_teacher(teacher(identifier=9))


def test_administrator_manages_any_course() -> None:
    admin = User(
        full_name="Админ",
        email=Email("admin@example.com"),
        role=Role.ADMIN,
        password_hash="hash",
        id=11,
    )
    course().require_teacher(admin)


def test_administrator_cannot_grade() -> None:
    admin = User(
        full_name="Админ",
        email=Email("admin@example.com"),
        role=Role.ADMIN,
        password_hash="hash",
        id=11,
    )
    with pytest.raises(ForbiddenError):
        course().require_grader(admin)


def test_course_teacher_is_allowed_to_grade() -> None:
    course().require_grader(teacher())


def test_assignment_rejects_naive_deadline() -> None:
    with pytest.raises(DomainError, match="часовым поясом"):
        Assignment(title="Эссе", deadline=datetime(2026, 9, 10), max_score=10, max_attempts=1)


@pytest.mark.parametrize("score", [0, 1001])
def test_assignment_limits_max_score(score: int) -> None:
    with pytest.raises(DomainError):
        Assignment(title="Эссе", deadline=DEADLINE, max_score=score, max_attempts=1)


def test_lesson_position_starts_from_one() -> None:
    with pytest.raises(DomainError):
        Lesson(title="Урок", position=0)


def test_course_rejects_zero_capacity() -> None:
    with pytest.raises(DomainError):
        Course(title="Курс", teacher_id=1, capacity=0)


def test_assignment_counts_attempt_from_used_count() -> None:
    plan = assignment().plan_attempt(DEADLINE, attempts_used=2, policy=NoPenalty())
    assert (plan.attempt_no, plan.penalty_percent, plan.late) == (3, 0, False)


def test_exhausted_attempts_block_submission() -> None:
    with pytest.raises(ConflictError, match="лимит попыток"):
        assignment(max_attempts=2).plan_attempt(DEADLINE, attempts_used=2, policy=NoPenalty())


def test_rejecting_policy_refuses_late_solution() -> None:
    late_moment = DEADLINE.replace(minute=1)
    with pytest.raises(DomainError, match="дедлайн прошёл"):
        assignment().plan_attempt(late_moment, attempts_used=0, policy=RejectLateSubmission())
