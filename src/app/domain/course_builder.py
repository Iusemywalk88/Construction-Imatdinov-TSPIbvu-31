from dataclasses import dataclass
from datetime import datetime
from typing import Self

from app.domain.courses import DEFAULT_CAPACITY, Assignment, Course, Lesson
from app.domain.errors import DomainError


@dataclass(frozen=True, slots=True)
class AssignmentDraft:
    title: str
    deadline: datetime
    max_score: int
    max_attempts: int


@dataclass(frozen=True, slots=True)
class LessonDraft:
    title: str
    assignment: AssignmentDraft | None = None


@dataclass(frozen=True, slots=True)
class CourseDraft:
    title: str
    teacher_id: int
    description: str = ""
    capacity: int = DEFAULT_CAPACITY
    lessons: tuple[LessonDraft, ...] = ()


def _assignment_from(draft: AssignmentDraft) -> Assignment:
    return Assignment(
        title=draft.title,
        deadline=draft.deadline,
        max_score=draft.max_score,
        max_attempts=draft.max_attempts,
    )


def _lesson_from(draft: LessonDraft, position: int) -> Lesson:
    assignment = None if draft.assignment is None else _assignment_from(draft.assignment)
    return Lesson(title=draft.title, position=position, assignment=assignment)


class CourseBuilder:
    def __init__(self) -> None:
        self._title: str | None = None
        self._teacher_id: int | None = None
        self._description = ""
        self._capacity = DEFAULT_CAPACITY
        self._lessons: list[Lesson] = []

    def titled(self, title: str) -> Self:
        self._title = title
        return self

    def described(self, description: str) -> Self:
        self._description = description
        return self

    def taught_by(self, teacher_id: int) -> Self:
        self._teacher_id = teacher_id
        return self

    def with_capacity(self, capacity: int) -> Self:
        self._capacity = capacity
        return self

    def with_lesson(self, draft: LessonDraft) -> Self:
        self._lessons.append(_lesson_from(draft, len(self._lessons) + 1))
        return self

    def build(self) -> Course:
        if self._title is None or not self._title.strip():
            raise DomainError("Курс собирается без названия")
        if self._teacher_id is None or self._teacher_id <= 0:
            raise DomainError("Курс собирается без преподавателя")
        return Course(
            title=self._title,
            teacher_id=self._teacher_id,
            description=self._description,
            capacity=self._capacity,
            lessons=list(self._lessons),
        )


def build_course(draft: CourseDraft) -> Course:
    builder = (
        CourseBuilder().titled(draft.title).described(draft.description).taught_by(draft.teacher_id)
    )
    builder.with_capacity(draft.capacity)
    for lesson in draft.lessons:
        builder.with_lesson(lesson)
    return builder.build()
