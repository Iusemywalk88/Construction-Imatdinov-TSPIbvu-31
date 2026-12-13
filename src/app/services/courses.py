from app.domain.course_builder import CourseDraft, build_course
from app.domain.courses import Course
from app.domain.errors import DomainError, ForbiddenError, NotFoundError
from app.domain.ports import Clock, CourseRepository, Page
from app.domain.users import User


class CourseService:
    def __init__(self, courses: CourseRepository, clock: Clock) -> None:
        self._courses = courses
        self._clock = clock

    def create(self, actor: User, draft: CourseDraft) -> Course:
        if actor.id is None:
            raise DomainError("Курс создаёт несохранённый пользователь")
        if not actor.is_teacher() and not actor.is_admin():
            raise ForbiddenError("Создавать курсы может только преподаватель")
        if draft.teacher_id != actor.id and not actor.is_admin():
            raise ForbiddenError("Нельзя создать курс от имени другого преподавателя")
        return self._courses.add(build_course(draft))

    def publish(self, actor: User, course_id: int) -> Course:
        course = self.get(course_id)
        course.require_teacher(actor)
        course.publish(self._clock.now())
        return self._courses.save(course)

    def archive(self, actor: User, course_id: int) -> Course:
        course = self.get(course_id)
        course.require_teacher(actor)
        course.archive()
        return self._courses.save(course)

    def get(self, course_id: int) -> Course:
        course = self._courses.get(course_id)
        if course is None:
            raise NotFoundError(f"Курс {course_id} не найден")
        return course

    def page(self, *, limit: int, offset: int, teacher_id: int | None = None) -> Page[Course]:
        return self._courses.page(limit=limit, offset=offset, teacher_id=teacher_id)

    def mine(self, actor: User, *, limit: int, offset: int) -> Page[Course]:
        if actor.id is None or not actor.is_teacher():
            raise ForbiddenError("Список своих курсов доступен только преподавателю")
        return self._courses.page(limit=limit, offset=offset, teacher_id=actor.id)
