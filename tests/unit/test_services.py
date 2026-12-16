from datetime import UTC, datetime

import pytest

from app.adapters.clock import ManualClock
from app.adapters.notifications import RecordingNotifier
from app.domain.course_builder import CourseDraft, LessonDraft
from app.domain.courses import Course
from app.domain.errors import ConflictError, DomainError, ForbiddenError, NotFoundError
from app.domain.users import Role, User
from app.domain.values import Email
from app.services.courses import CourseService
from app.services.enrollments import EnrollmentService
from app.services.reports import ReportService
from app.services.submissions import ReviewDecision, SubmissionService

LATE_MOMENT = datetime(2026, 9, 12, 12, 0, tzinfo=UTC)


def assignment_id(course: Course) -> int:
    assignment = course.lessons[0].assignment
    assert assignment is not None
    assert assignment.id is not None
    return assignment.id


def test_student_enrollment_is_notified(
    enrollment_service: EnrollmentService,
    notifier: RecordingNotifier,
    student: User,
    course: Course,
) -> None:
    enrollment = enrollment_service.enroll(student, course.id or 0)
    assert (enrollment.course_id, enrollment.student_id) == (course.id, student.id)
    assert notifier.messages == ["student@example.com записан на курс Основы Python"]


def test_second_enrollment_conflicts(
    enrollment_service: EnrollmentService, student: User, course: Course
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    with pytest.raises(ConflictError, match="уже записан"):
        enrollment_service.enroll(student, course.id or 0)


def test_full_course_conflicts(
    enrollment_service: EnrollmentService,
    student: User,
    second_student: User,
    course: Course,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    enrollment_service.enroll(second_student, course.id or 0)
    third = User(
        full_name="Третий",
        email=Email("third@example.com"),
        role=Role.STUDENT,
        password_hash="hash",
        id=99,
    )
    with pytest.raises(ConflictError, match="нет свободных мест"):
        enrollment_service.enroll(third, course.id or 0)


def test_enrollment_into_missing_course_fails(
    enrollment_service: EnrollmentService, student: User
) -> None:
    with pytest.raises(NotFoundError):
        enrollment_service.enroll(student, 404)


def test_student_sees_only_own_enrollments(
    enrollment_service: EnrollmentService,
    student: User,
    second_student: User,
    course: Course,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    page = enrollment_service.page(student, limit=10, offset=0)
    assert page.total == 1
    assert page.items[0].student_id == student.id
    assert enrollment_service.page(second_student, limit=10, offset=0).total == 0


def test_submission_assigns_first_attempt(
    enrollment_service: EnrollmentService,
    submission_service: SubmissionService,
    student: User,
    course: Course,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    submission = submission_service.submit(student, assignment_id(course), "Мой ответ")
    assert (submission.attempt_no, submission.penalty_percent) == (1, 0)
    assert submission.status.value == "submitted"


def test_submission_requires_enrollment(
    submission_service: SubmissionService, student: User, course: Course
) -> None:
    with pytest.raises(ConflictError, match="не записан"):
        submission_service.submit(student, assignment_id(course), "Мой ответ")


def test_teacher_cannot_submit(
    submission_service: SubmissionService, teacher: User, course: Course
) -> None:
    with pytest.raises(ConflictError, match="только студент"):
        submission_service.submit(teacher, assignment_id(course), "Мой ответ")


def test_late_submission_gets_penalty(
    enrollment_service: EnrollmentService,
    submission_service: SubmissionService,
    student: User,
    course: Course,
    clock: ManualClock,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    clock.advance(LATE_MOMENT)
    submission = submission_service.submit(student, assignment_id(course), "Мой ответ")
    assert submission.penalty_percent == 20


def test_attempt_limit_applies(
    enrollment_service: EnrollmentService,
    submission_service: SubmissionService,
    student: User,
    course: Course,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    for attempt in range(1, 4):
        submission = submission_service.submit(student, assignment_id(course), f"Ответ {attempt}")
        assert submission.attempt_no == attempt
    with pytest.raises(ConflictError, match="лимит попыток"):
        submission_service.submit(student, assignment_id(course), "Четвёртый")


def test_review_and_grade_flow(
    enrollment_service: EnrollmentService,
    submission_service: SubmissionService,
    student: User,
    teacher: User,
    course: Course,
    notifier: RecordingNotifier,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    submission = submission_service.submit(student, assignment_id(course), "Мой ответ")
    submission_service.start_review(teacher, submission.id or 0)
    graded = submission_service.decide(teacher, submission.id or 0, ReviewDecision("grade", 9))
    assert graded.status.value == "graded"
    assert graded.score == 9
    assert notifier.messages[-1] == "решение 1 оценено на 9 для student@example.com"


def test_grade_above_maximum_fails(
    enrollment_service: EnrollmentService,
    submission_service: SubmissionService,
    student: User,
    teacher: User,
    course: Course,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    submission = submission_service.submit(student, assignment_id(course), "Мой ответ")
    submission_service.start_review(teacher, submission.id or 0)
    with pytest.raises(DomainError, match="вне диапазона"):
        submission_service.decide(teacher, submission.id or 0, ReviewDecision("grade", 11))


def test_alien_teacher_cannot_grade(
    enrollment_service: EnrollmentService,
    submission_service: SubmissionService,
    student: User,
    course: Course,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    submission = submission_service.submit(student, assignment_id(course), "Мой ответ")
    alien = User(
        full_name="Чужой",
        email=Email("alien@example.com"),
        role=Role.TEACHER,
        password_hash="hash",
        id=77,
    )
    with pytest.raises(ForbiddenError):
        submission_service.decide(alien, submission.id or 0, ReviewDecision("grade", 5))


def test_return_flow_marks_submission_returned(
    enrollment_service: EnrollmentService,
    submission_service: SubmissionService,
    student: User,
    teacher: User,
    course: Course,
    notifier: RecordingNotifier,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    submission = submission_service.submit(student, assignment_id(course), "Мой ответ")
    submission_service.start_review(teacher, submission.id or 0)
    returned = submission_service.decide(
        teacher, submission.id or 0, ReviewDecision("return", comment="Нужны примеры")
    )
    assert returned.status.value == "returned"
    assert returned.feedback == "Нужны примеры"
    assert "возвращено" in notifier.messages[-1]


def test_unknown_decision_is_rejected(
    enrollment_service: EnrollmentService,
    submission_service: SubmissionService,
    student: User,
    teacher: User,
    course: Course,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    submission = submission_service.submit(student, assignment_id(course), "Мой ответ")
    submission_service.start_review(teacher, submission.id or 0)
    with pytest.raises(DomainError, match="Неизвестное решение"):
        submission_service.decide(teacher, submission.id or 0, ReviewDecision("approve", 5))


def test_submission_page_filters_by_assignment(
    enrollment_service: EnrollmentService,
    submission_service: SubmissionService,
    student: User,
    course: Course,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    identifier = assignment_id(course)
    submission_service.submit(student, identifier, "Первый")
    assert submission_service.page(student, limit=5, offset=0, assignment_id=identifier).total == 1
    assert submission_service.page(student, limit=5, offset=0, assignment_id=999).total == 0


def test_missing_submission_raises(submission_service: SubmissionService) -> None:
    with pytest.raises(NotFoundError):
        submission_service.get(404)


def test_course_report_includes_student_name(
    enrollment_service: EnrollmentService,
    submission_service: SubmissionService,
    report_service: ReportService,
    student: User,
    teacher: User,
    course: Course,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    submission = submission_service.submit(student, assignment_id(course), "Мой ответ")
    submission_service.start_review(teacher, submission.id or 0)
    submission_service.decide(teacher, submission.id or 0, ReviewDecision("grade", 8))
    report = report_service.course_report(teacher, course.id or 0, "text")
    assert "Иван Иванов" in report
    assert "Итог курса: 80.0 %" in report


def test_course_creation_requires_teacher_role(
    course_service: CourseService, student: User
) -> None:
    with pytest.raises(ForbiddenError):
        course_service.create(student, CourseDraft(title="Курс", teacher_id=student.id or 0))


def test_teacher_cannot_create_course_for_colleague(
    course_service: CourseService, teacher: User
) -> None:
    with pytest.raises(ForbiddenError):
        course_service.create(teacher, CourseDraft(title="Курс", teacher_id=(teacher.id or 0) + 1))


def test_publish_requires_assignment(course_service: CourseService, teacher: User) -> None:
    draft = CourseDraft(
        title="Черновик",
        teacher_id=teacher.id or 0,
        lessons=(LessonDraft(title="Пустой урок"),),
    )
    created = course_service.create(teacher, draft)
    with pytest.raises(ConflictError, match="без урока с заданием"):
        course_service.publish(teacher, created.id or 0)


def test_mine_returns_only_own_courses(
    course_service: CourseService, teacher: User, student: User
) -> None:
    course_service.create(teacher, CourseDraft(title="Курс", teacher_id=teacher.id or 0))
    assert course_service.mine(teacher, limit=10, offset=0).total == 1
    with pytest.raises(ForbiddenError):
        course_service.mine(student, limit=10, offset=0)


def test_archive_changes_status(
    course_service: CourseService, teacher: User, course: Course
) -> None:
    archived = course_service.archive(teacher, course.id or 0)
    assert archived.status.value == "archived"
    with pytest.raises(ConflictError):
        course_service.archive(teacher, course.id or 0)


def test_missing_course_raises(course_service: CourseService) -> None:
    with pytest.raises(NotFoundError):
        course_service.get(404)


def admin_user() -> User:
    return User(
        full_name="Админ",
        email=Email("admin@example.com"),
        role=Role.ADMIN,
        password_hash="hash",
        id=99,
    )


def test_administrator_cannot_take_submission_for_review(
    enrollment_service: EnrollmentService,
    submission_service: SubmissionService,
    student: User,
    course: Course,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    submission = submission_service.submit(student, assignment_id(course), "Мой ответ")
    with pytest.raises(ForbiddenError):
        submission_service.start_review(admin_user(), submission.id or 0)


def test_administrator_cannot_grade(
    enrollment_service: EnrollmentService,
    submission_service: SubmissionService,
    student: User,
    teacher: User,
    course: Course,
) -> None:
    enrollment_service.enroll(student, course.id or 0)
    submission = submission_service.submit(student, assignment_id(course), "Мой ответ")
    submission_service.start_review(teacher, submission.id or 0)
    with pytest.raises(ForbiddenError):
        submission_service.decide(admin_user(), submission.id or 0, ReviewDecision("grade", 5))
