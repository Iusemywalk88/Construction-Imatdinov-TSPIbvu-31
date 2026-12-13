from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    AssignmentRow,
    CourseRow,
    EnrollmentRow,
    LessonRow,
    ReviewRow,
    SubmissionRow,
    UserRow,
)
from app.domain.courses import Assignment, Course, CourseStatus, Lesson
from app.domain.enrollments import Enrollment
from app.domain.errors import ConflictError, DomainError, NotFoundError
from app.domain.ports import CursorPage, Page
from app.domain.submissions import Review, Submission, SubmissionStatus
from app.domain.users import Role, User
from app.domain.values import Email


def as_utc(moment: datetime) -> datetime:
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)


def _moment(moment: datetime | None) -> datetime | None:
    return None if moment is None else as_utc(moment)


def _user(row: UserRow) -> User:
    return User(
        full_name=row.full_name,
        email=Email(row.email),
        role=Role(row.role),
        password_hash=row.password_hash,
        id=row.id,
    )


def _assignment(row: AssignmentRow, course_id: int) -> Assignment:
    return Assignment(
        title=row.title,
        deadline=as_utc(row.deadline),
        max_score=row.max_score,
        max_attempts=row.max_attempts,
        id=row.id,
        lesson_id=row.lesson_id,
        course_id=course_id,
    )


def _lesson(row: LessonRow, assignment: Assignment | None) -> Lesson:
    return Lesson(
        title=row.title,
        position=row.position,
        assignment=assignment,
        id=row.id,
        course_id=row.course_id,
    )


def _course(row: CourseRow, lessons: Sequence[Lesson]) -> Course:
    return Course(
        title=row.title,
        teacher_id=row.teacher_id,
        description=row.description,
        capacity=row.capacity,
        status=CourseStatus(row.status),
        lessons=list(lessons),
        id=row.id,
        published_at=_moment(row.published_at),
    )


def _enrollment(row: EnrollmentRow) -> Enrollment:
    return Enrollment(
        course_id=row.course_id,
        student_id=row.student_id,
        enrolled_at=as_utc(row.enrolled_at),
        id=row.id,
    )


def _submission(row: SubmissionRow) -> Submission:
    return Submission(
        assignment_id=row.assignment_id,
        student_id=row.student_id,
        attempt_no=row.attempt_no,
        content=row.content,
        submitted_at=as_utc(row.submitted_at),
        status=SubmissionStatus(row.status),
        penalty_percent=row.penalty_percent,
        score=row.score,
        max_score=row.max_score,
        reviewer_id=row.reviewer_id,
        reviewed_at=_moment(row.reviewed_at),
        feedback=row.feedback,
        course_id=row.course_id,
        id=row.id,
    )


def _review(row: ReviewRow) -> Review:
    return Review(
        submission_id=row.submission_id,
        reviewer_id=row.reviewer_id,
        course_id=row.course_id,
        score=row.score,
        comment=row.comment,
        created_at=as_utc(row.created_at),
        id=row.id,
    )


def _count(session: Session, query: Select[int]) -> int:
    return int(session.scalar(query) or 0)


class SqlUserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, user: User) -> User:
        row = UserRow(
            email=user.email.value,
            full_name=user.full_name,
            role=str(user.role),
            password_hash=user.password_hash,
            created_at=datetime.now(UTC),
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as error:
            raise ConflictError(f"Пользователь с email {user.email} уже зарегистрирован") from error
        return _user(row)

    def get(self, user_id: int) -> User | None:
        row = self._session.get(UserRow, user_id)
        return None if row is None else _user(row)

    def find_by_email(self, email: str) -> User | None:
        row = self._session.scalar(select(UserRow).where(UserRow.email == email.strip().lower()))
        return None if row is None else _user(row)

    def page(self, *, limit: int, offset: int) -> Page[User]:
        total = _count(self._session, select(func.count()).select_from(UserRow))
        rows = self._session.scalars(
            select(UserRow).order_by(UserRow.id).limit(limit).offset(offset)
        )
        return Page(items=[_user(row) for row in rows], total=total, limit=limit, offset=offset)


class SqlCourseRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, course: Course) -> Course:
        row = CourseRow(
            teacher_id=course.teacher_id,
            title=course.title,
            description=course.description,
            capacity=course.capacity,
            status=str(course.status),
            published_at=course.published_at,
            created_at=datetime.now(UTC),
        )
        self._session.add(row)
        self._session.flush()
        return self._with_lessons(row, course.lessons)

    def save(self, course: Course) -> Course:
        if course.id is None:
            raise DomainError("Курс без идентификатора не сохраняется")
        row = self._session.get(CourseRow, course.id)
        if row is None:
            raise NotFoundError(f"Курс {course.id} не найден")
        row.title = course.title
        row.description = course.description
        row.capacity = course.capacity
        row.status = str(course.status)
        row.published_at = course.published_at
        self._session.flush()
        return course

    def get(self, course_id: int) -> Course | None:
        row = self._session.get(CourseRow, course_id)
        if row is None:
            return None
        return _course(row, self._lessons_of([row.id]).get(row.id, []))

    def find_assignment(self, assignment_id: int) -> Assignment | None:
        row = self._session.get(AssignmentRow, assignment_id)
        if row is None:
            return None
        lesson = self._session.get(LessonRow, row.lesson_id)
        if lesson is None:
            raise NotFoundError(f"Урок {row.lesson_id} не найден")
        return _assignment(row, lesson.course_id)

    def page(self, *, limit: int, offset: int, teacher_id: int | None = None) -> Page[Course]:
        count_query = select(func.count()).select_from(CourseRow)
        query = select(CourseRow)
        if teacher_id is not None:
            count_query = count_query.where(CourseRow.teacher_id == teacher_id)
            query = query.where(CourseRow.teacher_id == teacher_id)
        total = _count(self._session, count_query)
        rows = list(self._session.scalars(query.order_by(CourseRow.id).limit(limit).offset(offset)))
        lessons = self._lessons_of([row.id for row in rows])
        items = [_course(row, lessons.get(row.id, [])) for row in rows]
        return Page(items=items, total=total, limit=limit, offset=offset)

    def _with_lessons(self, row: CourseRow, lessons: Sequence[Lesson]) -> Course:
        stored = []
        for lesson in lessons:
            lesson_row = LessonRow(course_id=row.id, title=lesson.title, position=lesson.position)
            self._session.add(lesson_row)
            self._session.flush()
            assignment = None
            if lesson.assignment is not None:
                source = lesson.assignment
                assignment_row = AssignmentRow(
                    lesson_id=lesson_row.id,
                    title=source.title,
                    deadline=source.deadline,
                    max_score=source.max_score,
                    max_attempts=source.max_attempts,
                )
                self._session.add(assignment_row)
                self._session.flush()
                assignment = _assignment(assignment_row, row.id)
            stored.append(_lesson(lesson_row, assignment))
        return _course(row, stored)

    def _lessons_of(self, course_ids: Sequence[int]) -> dict[int, list[Lesson]]:
        if not course_ids:
            return {}
        lesson_rows = list(
            self._session.scalars(
                select(LessonRow)
                .where(LessonRow.course_id.in_(course_ids))
                .order_by(LessonRow.position)
            )
        )
        lesson_ids = [row.id for row in lesson_rows]
        assignment_rows: list[AssignmentRow] = []
        if lesson_ids:
            assignment_rows = list(
                self._session.scalars(
                    select(AssignmentRow).where(AssignmentRow.lesson_id.in_(lesson_ids))
                )
            )
        by_lesson = {row.lesson_id: row for row in assignment_rows}
        grouped: dict[int, list[Lesson]] = {}
        for row in lesson_rows:
            found = by_lesson.get(row.id)
            assignment = None if found is None else _assignment(found, row.course_id)
            grouped.setdefault(row.course_id, []).append(_lesson(row, assignment))
        return grouped


class SqlEnrollmentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, enrollment: Enrollment) -> Enrollment:
        row = EnrollmentRow(
            course_id=enrollment.course_id,
            student_id=enrollment.student_id,
            enrolled_at=enrollment.enrolled_at,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as error:
            raise ConflictError("Студент уже записан на этот курс") from error
        return _enrollment(row)

    def get(self, enrollment_id: int) -> Enrollment | None:
        row = self._session.get(EnrollmentRow, enrollment_id)
        return None if row is None else _enrollment(row)

    def find(self, course_id: int, student_id: int) -> Enrollment | None:
        row = self._session.scalar(
            select(EnrollmentRow).where(
                EnrollmentRow.course_id == course_id, EnrollmentRow.student_id == student_id
            )
        )
        return None if row is None else _enrollment(row)

    def count_for_course(self, course_id: int) -> int:
        return _count(
            self._session,
            select(func.count())
            .select_from(EnrollmentRow)
            .where(EnrollmentRow.course_id == course_id),
        )

    def page(self, *, limit: int, offset: int, student_id: int | None = None) -> Page[Enrollment]:
        count_query = select(func.count()).select_from(EnrollmentRow)
        query = select(EnrollmentRow)
        if student_id is not None:
            count_query = count_query.where(EnrollmentRow.student_id == student_id)
            query = query.where(EnrollmentRow.student_id == student_id)
        total = _count(self._session, count_query)
        rows = self._session.scalars(query.order_by(EnrollmentRow.id).limit(limit).offset(offset))
        items = [_enrollment(row) for row in rows]
        return Page(items=items, total=total, limit=limit, offset=offset)


class SqlSubmissionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, submission: Submission) -> Submission:
        if submission.course_id is None:
            raise DomainError("Решение без курса не сохраняется")
        row = SubmissionRow(
            course_id=submission.course_id,
            assignment_id=submission.assignment_id,
            student_id=submission.student_id,
            attempt_no=submission.attempt_no,
            content=submission.content,
            submitted_at=submission.submitted_at,
            status=str(submission.status),
            score=submission.score,
            max_score=submission.max_score,
            penalty_percent=submission.penalty_percent,
            reviewer_id=submission.reviewer_id,
            reviewed_at=submission.reviewed_at,
            feedback=submission.feedback,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as error:
            raise ConflictError(
                f"Попытка {submission.attempt_no} уже существует для этого задания"
            ) from error
        return _submission(row)

    def save(self, submission: Submission) -> Submission:
        if submission.id is None:
            raise DomainError("Решение без идентификатора не сохраняется")
        row = self._session.get(SubmissionRow, submission.id)
        if row is None:
            raise NotFoundError(f"Решение {submission.id} не найдено")
        row.status = str(submission.status)
        row.score = submission.score
        row.max_score = submission.max_score
        row.penalty_percent = submission.penalty_percent
        row.reviewer_id = submission.reviewer_id
        row.reviewed_at = submission.reviewed_at
        row.feedback = submission.feedback
        self._session.flush()
        return submission

    def get(self, submission_id: int) -> Submission | None:
        row = self._session.get(SubmissionRow, submission_id)
        return None if row is None else _submission(row)

    def count_attempts(self, assignment_id: int, student_id: int) -> int:
        return _count(
            self._session,
            select(func.count())
            .select_from(SubmissionRow)
            .where(
                SubmissionRow.assignment_id == assignment_id,
                SubmissionRow.student_id == student_id,
            ),
        )

    def for_course(self, course_id: int) -> list[Submission]:
        rows = self._session.scalars(
            select(SubmissionRow)
            .where(SubmissionRow.course_id == course_id)
            .order_by(SubmissionRow.id)
        )
        return [_submission(row) for row in rows]

    def page(
        self,
        *,
        limit: int,
        offset: int,
        assignment_id: int | None = None,
        student_id: int | None = None,
    ) -> Page[Submission]:
        count_query = select(func.count()).select_from(SubmissionRow)
        query = select(SubmissionRow)
        if assignment_id is not None:
            count_query = count_query.where(SubmissionRow.assignment_id == assignment_id)
            query = query.where(SubmissionRow.assignment_id == assignment_id)
        if student_id is not None:
            count_query = count_query.where(SubmissionRow.student_id == student_id)
            query = query.where(SubmissionRow.student_id == student_id)
        total = _count(self._session, count_query)
        rows = self._session.scalars(query.order_by(SubmissionRow.id).limit(limit).offset(offset))
        items = [_submission(row) for row in rows]
        return Page(items=items, total=total, limit=limit, offset=offset)

    def page_by_course(
        self, course_id: int, *, limit: int, after_id: int | None
    ) -> CursorPage[Submission]:
        query = select(SubmissionRow).where(SubmissionRow.course_id == course_id)
        if after_id is not None:
            query = query.where(SubmissionRow.id > after_id)
        rows = list(self._session.scalars(query.order_by(SubmissionRow.id).limit(limit + 1)))
        window = rows[:limit]
        next_cursor = window[-1].id if len(rows) > limit and window else None
        return CursorPage(
            items=[_submission(row) for row in window], limit=limit, next_cursor=next_cursor
        )


class SqlReviewRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, review: Review) -> Review:
        row = ReviewRow(
            submission_id=review.submission_id,
            reviewer_id=review.reviewer_id,
            course_id=review.course_id,
            score=review.score,
            comment=review.comment,
            created_at=review.created_at,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as error:
            raise ConflictError("Решение уже проверено") from error
        return _review(row)

    def by_submission(self, submission_id: int) -> list[Review]:
        rows = self._session.scalars(
            select(ReviewRow).where(ReviewRow.submission_id == submission_id).order_by(ReviewRow.id)
        )
        return [_review(row) for row in rows]
