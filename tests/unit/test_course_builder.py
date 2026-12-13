from datetime import UTC, datetime

import pytest

from app.domain.course_builder import (
    AssignmentDraft,
    CourseBuilder,
    CourseDraft,
    LessonDraft,
    build_course,
)
from app.domain.courses import CourseStatus
from app.domain.errors import DomainError

DEADLINE = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)


def draft_lesson(title: str) -> LessonDraft:
    return LessonDraft(
        title=title,
        assignment=AssignmentDraft(
            title=f"Задание к «{title}»", deadline=DEADLINE, max_score=10, max_attempts=2
        ),
    )


def test_builder_assigns_positions_in_order() -> None:
    course = (
        CourseBuilder()
        .titled("Основы Python")
        .taught_by(7)
        .with_capacity(15)
        .with_lesson(draft_lesson("Введение"))
        .with_lesson(draft_lesson("Функции"))
        .build()
    )
    assert [lesson.position for lesson in course.lessons] == [1, 2]
    assert [lesson.title for lesson in course.lessons] == ["Введение", "Функции"]
    assert course.capacity == 15
    assert course.status is CourseStatus.DRAFT


def test_builder_keeps_lesson_without_assignment() -> None:
    course = CourseBuilder().titled("Курс").taught_by(1).with_lesson(LessonDraft("Обзор")).build()
    assert course.lessons[0].assignment is None
    assert course.assigned_lessons() == []


def test_builder_requires_title() -> None:
    with pytest.raises(DomainError, match="без названия"):
        CourseBuilder().taught_by(1).build()


def test_builder_requires_teacher() -> None:
    with pytest.raises(DomainError, match="без преподавателя"):
        CourseBuilder().titled("Курс").build()


def test_build_course_reads_draft() -> None:
    draft = CourseDraft(
        title="Алгоритмы",
        teacher_id=4,
        description="Сортировки и графы",
        capacity=40,
        lessons=(draft_lesson("Сортировки"),),
    )
    course = build_course(draft)
    assert (course.title, course.teacher_id, course.capacity) == ("Алгоритмы", 4, 40)
    assert course.lessons[0].assignment is not None
    assert course.lessons[0].assignment.max_attempts == 2
