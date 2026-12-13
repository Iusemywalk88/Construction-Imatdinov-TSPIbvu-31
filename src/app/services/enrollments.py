from app.domain.courses import Course
from app.domain.enrollments import Enrollment
from app.domain.errors import DomainError, NotFoundError
from app.domain.ports import (
    Clock,
    CourseRepository,
    EnrollmentRepository,
    Notifier,
    Page,
)
from app.domain.users import User


class EnrollmentService:
    def __init__(
        self,
        courses: CourseRepository,
        enrollments: EnrollmentRepository,
        clock: Clock,
        notifier: Notifier,
    ) -> None:
        self._courses = courses
        self._enrollments = enrollments
        self._clock = clock
        self._notifier = notifier

    def enroll(self, actor: User, course_id: int) -> Enrollment:
        if actor.id is None:
            raise DomainError("Записываться может только сохранённый пользователь")
        course = self._require_course(course_id)
        existing = self._enrollments.find(course_id, actor.id)
        enrollment = course.enroll(
            student=actor,
            enrolled_count=self._enrollments.count_for_course(course_id),
            already_enrolled=existing is not None,
            at=self._clock.now(),
        )
        stored = self._enrollments.add(enrollment)
        self._notifier.enrollment_created(stored, actor, course.title)
        return stored

    def get(self, enrollment_id: int) -> Enrollment:
        enrollment = self._enrollments.get(enrollment_id)
        if enrollment is None:
            raise NotFoundError(f"Запись {enrollment_id} не найдена")
        return enrollment

    def page(self, actor: User, *, limit: int, offset: int) -> Page[Enrollment]:
        if actor.id is None:
            raise DomainError("Список записей доступен только сохранённому пользователю")
        student_id = actor.id if actor.is_student() else None
        return self._enrollments.page(limit=limit, offset=offset, student_id=student_id)

    def course_of(self, enrollment: Enrollment) -> Course:
        return self._require_course(enrollment.course_id)

    def _require_course(self, course_id: int) -> Course:
        course = self._courses.get(course_id)
        if course is None:
            raise NotFoundError(f"Курс {course_id} не найден")
        return course
