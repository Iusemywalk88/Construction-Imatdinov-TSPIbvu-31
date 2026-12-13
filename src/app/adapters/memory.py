from dataclasses import replace

from app.domain.courses import Assignment, Course, Lesson
from app.domain.enrollments import Enrollment
from app.domain.errors import ConflictError
from app.domain.ports import CursorPage, Page
from app.domain.submissions import Review, Submission
from app.domain.users import User


class InMemoryUserRepository:
    def __init__(self) -> None:
        self._users: dict[int, User] = {}
        self._next_id = 1

    def add(self, user: User) -> User:
        if self.find_by_email(user.email.value) is not None:
            raise ConflictError(f"Пользователь с email {user.email} уже зарегистрирован")
        stored = replace(user, id=self._next_id)
        self._users[self._next_id] = stored
        self._next_id += 1
        return stored

    def get(self, user_id: int) -> User | None:
        return self._users.get(user_id)

    def find_by_email(self, email: str) -> User | None:
        normalized = email.strip().lower()
        return next((user for user in self._users.values() if user.email.value == normalized), None)

    def page(self, *, limit: int, offset: int) -> Page[User]:
        ordered = [self._users[key] for key in sorted(self._users)]
        return Page(
            items=ordered[offset : offset + limit], total=len(ordered), limit=limit, offset=offset
        )


def _copy_assignment(assignment: Assignment, lesson_id: int, course_id: int) -> Assignment:
    return Assignment(
        title=assignment.title,
        deadline=assignment.deadline,
        max_score=assignment.max_score,
        max_attempts=assignment.max_attempts,
        lesson_id=lesson_id,
        course_id=course_id,
    )


class InMemoryCourseRepository:
    def __init__(self) -> None:
        self._courses: dict[int, Course] = {}
        self._next_course_id = 1
        self._next_lesson_id = 1
        self._next_assignment_id = 1

    def add(self, course: Course) -> Course:
        course_id = self._next_course_id
        self._next_course_id += 1
        lessons: list[Lesson] = []
        for position, lesson in enumerate(course.lessons, start=1):
            lesson_id = self._next_lesson_id
            self._next_lesson_id += 1
            assignment = lesson.assignment
            stored_assignment = None
            if assignment is not None:
                stored_assignment = replace(
                    _copy_assignment(assignment, lesson_id, course_id),
                    id=self._next_assignment_id,
                )
                self._next_assignment_id += 1
            lessons.append(
                Lesson(
                    title=lesson.title,
                    position=position,
                    assignment=stored_assignment,
                    id=lesson_id,
                    course_id=course_id,
                )
            )
        stored = Course(
            title=course.title,
            teacher_id=course.teacher_id,
            description=course.description,
            capacity=course.capacity,
            status=course.status,
            lessons=lessons,
            id=course_id,
            published_at=course.published_at,
        )
        self._courses[course_id] = stored
        return stored

    def save(self, course: Course) -> Course:
        if course.id is None or course.id not in self._courses:
            raise ConflictError("Курс не сохранён")
        self._courses[course.id] = course
        return course

    def get(self, course_id: int) -> Course | None:
        return self._courses.get(course_id)

    def find_assignment(self, assignment_id: int) -> Assignment | None:
        for course in self._courses.values():
            for lesson in course.lessons:
                assignment = lesson.assignment
                if assignment is not None and assignment.id == assignment_id:
                    return assignment
        return None

    def page(self, *, limit: int, offset: int, teacher_id: int | None = None) -> Page[Course]:
        ordered = [self._courses[key] for key in sorted(self._courses)]
        if teacher_id is not None:
            ordered = [course for course in ordered if course.teacher_id == teacher_id]
        return Page(
            items=ordered[offset : offset + limit], total=len(ordered), limit=limit, offset=offset
        )


class InMemoryEnrollmentRepository:
    def __init__(self) -> None:
        self._enrollments: dict[int, Enrollment] = {}
        self._next_id = 1

    def add(self, enrollment: Enrollment) -> Enrollment:
        if self.find(enrollment.course_id, enrollment.student_id) is not None:
            raise ConflictError("Студент уже записан на этот курс")
        stored = replace(enrollment, id=self._next_id)
        self._enrollments[self._next_id] = stored
        self._next_id += 1
        return stored

    def get(self, enrollment_id: int) -> Enrollment | None:
        return self._enrollments.get(enrollment_id)

    def find(self, course_id: int, student_id: int) -> Enrollment | None:
        return next(
            (
                enrollment
                for enrollment in self._enrollments.values()
                if enrollment.course_id == course_id and enrollment.student_id == student_id
            ),
            None,
        )

    def count_for_course(self, course_id: int) -> int:
        return sum(1 for item in self._enrollments.values() if item.course_id == course_id)

    def page(self, *, limit: int, offset: int, student_id: int | None = None) -> Page[Enrollment]:
        ordered = [self._enrollments[key] for key in sorted(self._enrollments)]
        if student_id is not None:
            ordered = [item for item in ordered if item.student_id == student_id]
        return Page(
            items=ordered[offset : offset + limit], total=len(ordered), limit=limit, offset=offset
        )


class InMemorySubmissionRepository:
    def __init__(self) -> None:
        self._submissions: dict[int, Submission] = {}
        self._next_id = 1

    def add(self, submission: Submission) -> Submission:
        if (
            self.count_attempts(submission.assignment_id, submission.student_id)
            >= submission.attempt_no
        ):
            raise ConflictError(f"Попытка {submission.attempt_no} уже существует для этого задания")
        stored = replace(submission, id=self._next_id)
        self._submissions[self._next_id] = stored
        self._next_id += 1
        return stored

    def save(self, submission: Submission) -> Submission:
        if submission.id is None or submission.id not in self._submissions:
            raise ConflictError("Решение не сохранено")
        self._submissions[submission.id] = submission
        return submission

    def get(self, submission_id: int) -> Submission | None:
        return self._submissions.get(submission_id)

    def count_attempts(self, assignment_id: int, student_id: int) -> int:
        return sum(
            1
            for item in self._submissions.values()
            if item.assignment_id == assignment_id and item.student_id == student_id
        )

    def for_course(self, course_id: int) -> list[Submission]:
        return [
            self._submissions[key]
            for key in sorted(self._submissions)
            if self._submissions[key].course_id == course_id
        ]

    def page(
        self,
        *,
        limit: int,
        offset: int,
        assignment_id: int | None = None,
        student_id: int | None = None,
    ) -> Page[Submission]:
        ordered = [self._submissions[key] for key in sorted(self._submissions)]
        if assignment_id is not None:
            ordered = [item for item in ordered if item.assignment_id == assignment_id]
        if student_id is not None:
            ordered = [item for item in ordered if item.student_id == student_id]
        return Page(
            items=ordered[offset : offset + limit], total=len(ordered), limit=limit, offset=offset
        )

    def page_by_course(
        self, course_id: int, *, limit: int, after_id: int | None
    ) -> CursorPage[Submission]:
        ordered = [
            self._submissions[key]
            for key in sorted(self._submissions)
            if self._submissions[key].course_id == course_id
            and (after_id is None or key > after_id)
        ]
        window = ordered[:limit]
        next_cursor = window[-1].id if len(ordered) > limit and window[-1].id is not None else None
        return CursorPage(items=window, limit=limit, next_cursor=next_cursor)


class InMemoryReviewRepository:
    def __init__(self) -> None:
        self._reviews: dict[int, Review] = {}
        self._next_id = 1

    def add(self, review: Review) -> Review:
        stored = replace(review, id=self._next_id)
        self._reviews[self._next_id] = stored
        self._next_id += 1
        return stored

    def by_submission(self, submission_id: int) -> list[Review]:
        return [
            self._reviews[key]
            for key in sorted(self._reviews)
            if self._reviews[key].submission_id == submission_id
        ]
