from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from app.domain.enrollments import Enrollment
from app.domain.errors import ConflictError, DomainError, ForbiddenError
from app.domain.penalties import LatePenaltyPolicy
from app.domain.users import User

COURSE_TITLE_MAX_LENGTH = 200
COURSE_DESCRIPTION_MAX_LENGTH = 2000
DEFAULT_CAPACITY = 30
MAX_CAPACITY = 500
LESSON_TITLE_MAX_LENGTH = 200
ASSIGNMENT_TITLE_MAX_LENGTH = 200
MAX_SCORE_CEILING = 1000
ATTEMPT_LIMIT_CEILING = 100


class CourseStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


@dataclass(frozen=True, slots=True)
class AttemptPlan:
    attempt_no: int
    penalty_percent: int
    late: bool


@dataclass(slots=True)
class Assignment:
    title: str
    deadline: datetime
    max_score: int
    max_attempts: int
    id: int | None = None
    lesson_id: int | None = None
    course_id: int | None = None

    def __post_init__(self) -> None:
        title = self.title.strip()
        if not title:
            raise DomainError("Название задания не может быть пустым")
        if len(title) > ASSIGNMENT_TITLE_MAX_LENGTH:
            raise DomainError(f"Название задания длиннее {ASSIGNMENT_TITLE_MAX_LENGTH} символов")
        self.title = title
        if self.deadline.tzinfo is None:
            raise DomainError("Дедлайн задания должен быть с часовым поясом")
        if not 1 <= self.max_score <= MAX_SCORE_CEILING:
            raise DomainError(f"Максимальный балл должен быть от 1 до {MAX_SCORE_CEILING}")
        if not 1 <= self.max_attempts <= ATTEMPT_LIMIT_CEILING:
            raise DomainError(f"Лимит попыток должен быть от 1 до {ATTEMPT_LIMIT_CEILING}")

    def late_by(self, at: datetime) -> timedelta:
        return at - self.deadline

    def plan_attempt(
        self, at: datetime, attempts_used: int, policy: LatePenaltyPolicy
    ) -> AttemptPlan:
        if attempts_used >= self.max_attempts:
            raise ConflictError(
                f"Задание «{self.title}»: лимит попыток {self.max_attempts} исчерпан"
            )
        late_by = self.late_by(at)
        if late_by > timedelta(0) and not policy.accepts_late():
            raise DomainError(
                f"Задание «{self.title}»: дедлайн прошёл, поздние решения не принимаются"
            )
        return AttemptPlan(
            attempt_no=attempts_used + 1,
            penalty_percent=policy.penalty_percent(late_by),
            late=late_by > timedelta(0),
        )


@dataclass(slots=True)
class Lesson:
    title: str
    position: int
    assignment: Assignment | None = None
    id: int | None = None
    course_id: int | None = None

    def __post_init__(self) -> None:
        title = self.title.strip()
        if not title:
            raise DomainError("Название урока не может быть пустым")
        if len(title) > LESSON_TITLE_MAX_LENGTH:
            raise DomainError(f"Название урока длиннее {LESSON_TITLE_MAX_LENGTH} символов")
        self.title = title
        if self.position < 1:
            raise DomainError("Позиция урока начинается с единицы")


@dataclass(slots=True)
class Course:
    title: str
    teacher_id: int
    description: str = ""
    capacity: int = DEFAULT_CAPACITY
    status: CourseStatus = CourseStatus.DRAFT
    lessons: list[Lesson] = field(default_factory=list)
    id: int | None = None
    published_at: datetime | None = None

    def __post_init__(self) -> None:
        title = self.title.strip()
        if not title:
            raise DomainError("Название курса не может быть пустым")
        if len(title) > COURSE_TITLE_MAX_LENGTH:
            raise DomainError(f"Название курса длиннее {COURSE_TITLE_MAX_LENGTH} символов")
        self.title = title
        if len(self.description) > COURSE_DESCRIPTION_MAX_LENGTH:
            raise DomainError(f"Описание длиннее {COURSE_DESCRIPTION_MAX_LENGTH} символов")
        if not 1 <= self.capacity <= MAX_CAPACITY:
            raise DomainError(f"Число мест должно быть от 1 до {MAX_CAPACITY}")
        if self.teacher_id <= 0:
            raise DomainError("У курса должен быть преподаватель")

    def assigned_lessons(self) -> list[Lesson]:
        return [lesson for lesson in self.lessons if lesson.assignment is not None]

    def publish(self, now: datetime) -> None:
        if self.status is CourseStatus.PUBLISHED:
            raise ConflictError(f"Курс «{self.title}» уже опубликован")
        if self.status is CourseStatus.ARCHIVED:
            raise ConflictError(f"Курс «{self.title}» снят с публикации и не публикуется заново")
        if not self.assigned_lessons():
            raise ConflictError(
                f"Курс «{self.title}»: нельзя опубликовать курс без урока с заданием"
            )
        self.status = CourseStatus.PUBLISHED
        self.published_at = now

    def archive(self) -> None:
        if self.status is CourseStatus.ARCHIVED:
            raise ConflictError(f"Курс «{self.title}» уже снят с публикации")
        self.status = CourseStatus.ARCHIVED

    def enroll(
        self, student: User, enrolled_count: int, already_enrolled: bool, at: datetime
    ) -> Enrollment:
        if student.id is None:
            raise DomainError("Нельзя записать пользователя без идентификатора")
        if not student.is_student():
            raise ForbiddenError("Записываться на курс может только студент")
        if self.id is None:
            raise DomainError("Нельзя записаться на курс без идентификатора")
        if self.status is not CourseStatus.PUBLISHED:
            raise ConflictError(f"Курс «{self.title}» не опубликован")
        if already_enrolled:
            raise ConflictError(f"Студент уже записан на курс «{self.title}»")
        if enrolled_count >= self.capacity:
            raise ConflictError(f"На курсе «{self.title}» нет свободных мест")
        return Enrollment(course_id=self.id, student_id=student.id, enrolled_at=at)

    def require_teacher(self, actor: User) -> None:
        if actor.is_admin():
            return
        if not actor.is_teacher() or actor.id != self.teacher_id:
            raise ForbiddenError(f"Курс «{self.title}» ведёт другой преподаватель")

    def require_grader(self, actor: User) -> None:
        if not actor.is_teacher() or actor.id != self.teacher_id:
            raise ForbiddenError(
                f"Проверять решения курса «{self.title}» может только его преподаватель"
            )

    def find_assignment(self, assignment_id: int) -> Assignment | None:
        for lesson in self.lessons:
            assignment = lesson.assignment
            if assignment is not None and assignment.id == assignment_id:
                return assignment
        return None
