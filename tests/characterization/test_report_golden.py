from datetime import UTC, datetime

from app.adapters.memory import InMemorySubmissionRepository
from app.domain.course_builder import AssignmentDraft, CourseDraft, LessonDraft
from app.domain.courses import Course
from app.domain.submissions import Submission, SubmissionStatus
from app.domain.users import Role, User
from app.services.courses import CourseService
from app.services.reports import ReportService
from app.services.users import UserService

DEADLINE = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)
SUBMITTED_AT = datetime(2026, 9, 9, 8, 30, tzinfo=UTC)


def seed_course(course_service: CourseService, teacher: User) -> Course:
    draft = CourseDraft(
        title="Основы Python",
        teacher_id=teacher.id or 0,
        lessons=(
            LessonDraft(
                title="Введение",
                assignment=AssignmentDraft(
                    title="Эссе", deadline=DEADLINE, max_score=10, max_attempts=3
                ),
            ),
        ),
    )
    created = course_service.create(teacher, draft)
    return course_service.publish(teacher, created.id or 0)


def seed_submission(
    repository: InMemorySubmissionRepository,
    course: Course,
    student: User,
    score: int,
    penalty: int,
) -> None:
    assignment = course.lessons[0].assignment
    repository.add(
        Submission(
            assignment_id=assignment.id if assignment else 0,
            student_id=student.id or 0,
            attempt_no=1,
            content="Мой ответ",
            submitted_at=SUBMITTED_AT,
            status=SubmissionStatus.GRADED,
            score=score,
            penalty_percent=penalty,
            max_score=10,
            course_id=course.id,
        )
    )


def prepared(
    user_service: UserService,
    course_service: CourseService,
    submissions: InMemorySubmissionRepository,
) -> tuple[User, Course]:
    teacher = user_service.register(
        "Мария Петрова", "teacher@example.com", "teacher-pass", Role.TEACHER
    )
    ivan = user_service.register("Иван Иванов", "ivan@example.com", "student-pass")
    petr = user_service.register("Пётр Петров", "petr@example.com", "student-pass")
    course = seed_course(course_service, teacher)
    seed_submission(submissions, course, ivan, 8, 0)
    seed_submission(submissions, course, petr, 3, 30)
    return teacher, course


def test_text_report_of_graded_course(
    user_service: UserService,
    course_service: CourseService,
    submissions: InMemorySubmissionRepository,
    report_service: ReportService,
) -> None:
    teacher, course = prepared(user_service, course_service, submissions)
    expected = "\n".join(
        [
            "Онлайн-курсы: отчёт по курсу",
            "-" * 60,
            f"{'Иван Иванов'.ljust(24)} попыток 1, балл 8/10, graded, зачтено, в срок",
            f"{'Пётр Петров'.ljust(24)} попыток 1, балл 2/10, graded, не зачтено, просрочено",
            "-" * 60,
            "Всего решений: 2",
            "Лучший результат: Иван Иванов (8/10)",
            "Итог курса: 50.0 %",
        ]
    )
    assert report_service.course_report(teacher, course.id or 0, "text") == expected + "\n"


def test_csv_report_of_graded_course(
    user_service: UserService,
    course_service: CourseService,
    submissions: InMemorySubmissionRepository,
    report_service: ReportService,
) -> None:
    teacher, course = prepared(user_service, course_service, submissions)
    expected = "\n".join(
        [
            "student,attempts,score,max,status,penalty",
            "Иван Иванов,1,8,10,graded,0",
            "Пётр Петров,1,2,10,graded,30",
            "overall,50.0",
        ]
    )
    assert report_service.course_report(teacher, course.id or 0, "csv") == expected + "\n"


def test_report_of_course_without_submissions(
    user_service: UserService,
    course_service: CourseService,
    report_service: ReportService,
) -> None:
    teacher = user_service.register(
        "Мария Петрова", "teacher@example.com", "teacher-pass", Role.TEACHER
    )
    course = seed_course(course_service, teacher)
    assert report_service.course_report(teacher, course.id or 0, "text") == (
        "Онлайн-курсы: отчёт по курсу\nПока нет ни одного решения\n"
    )
