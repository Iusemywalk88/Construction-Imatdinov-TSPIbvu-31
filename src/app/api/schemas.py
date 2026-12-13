from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.courses import Assignment, Course, Lesson
from app.domain.enrollments import Enrollment
from app.domain.submissions import Submission
from app.domain.users import User

MAX_IDENTIFIER = 2**63 - 1
MAX_LIMIT = 100
DEFAULT_LIMIT = 20
ReportFormat = Literal["text", "csv"]


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=200)
    role: Literal["student", "teacher"] = "student"


class UserRead(BaseModel):
    id: int
    full_name: str
    email: str
    role: str


class UserPage(BaseModel):
    items: list[UserRead]
    total: int
    limit: int
    offset: int


class AssignmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    deadline: datetime
    max_score: int = Field(ge=1, le=1000, strict=True)
    max_attempts: int = Field(ge=1, le=100, strict=True)


class LessonCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    assignment: AssignmentCreate | None = None


class CourseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    capacity: int = Field(default=30, ge=1, le=500, strict=True)
    lessons: list[LessonCreate] = Field(default_factory=list, max_length=50)


class AssignmentRead(BaseModel):
    id: int
    title: str
    deadline: datetime
    max_score: int
    max_attempts: int


class LessonRead(BaseModel):
    id: int
    title: str
    position: int
    assignment: AssignmentRead | None


class CourseRead(BaseModel):
    id: int
    teacher_id: int
    title: str
    description: str
    capacity: int
    status: str
    published_at: datetime | None
    lessons: list[LessonRead]


class CoursePage(BaseModel):
    items: list[CourseRead]
    total: int
    limit: int
    offset: int


class EnrollmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    course_id: int = Field(ge=1, le=MAX_IDENTIFIER, strict=True)


class EnrollmentRead(BaseModel):
    id: int
    course_id: int
    student_id: int
    enrolled_at: datetime


class EnrollmentPage(BaseModel):
    items: list[EnrollmentRead]
    total: int
    limit: int
    offset: int


class SubmissionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assignment_id: int = Field(ge=1, le=MAX_IDENTIFIER, strict=True)
    content: str = Field(min_length=1, max_length=20_000)


class SubmissionRead(BaseModel):
    id: int
    course_id: int | None
    assignment_id: int
    student_id: int
    attempt_no: int
    content: str
    submitted_at: datetime
    status: str
    score: int | None
    max_score: int | None
    penalty_percent: int
    reviewer_id: int | None
    reviewed_at: datetime | None
    feedback: str


class SubmissionPage(BaseModel):
    items: list[SubmissionRead]
    total: int
    limit: int
    offset: int


class SubmissionCursorPage(BaseModel):
    items: list[SubmissionRead]
    next_cursor: int | None
    limit: int


class GradeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: int = Field(ge=0, le=1000, strict=True)
    comment: str = Field(default="", max_length=2000)


class ReturnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comment: str = Field(min_length=1, max_length=2000)


class TokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    expires_in: int


class ReportResponse(BaseModel):
    format: str
    content: str


def user_out(user: User) -> UserRead:
    return UserRead(
        id=user.id or 0,
        full_name=user.full_name,
        email=str(user.email),
        role=str(user.role),
    )


def assignment_out(assignment: Assignment) -> AssignmentRead:
    return AssignmentRead(
        id=assignment.id or 0,
        title=assignment.title,
        deadline=assignment.deadline,
        max_score=assignment.max_score,
        max_attempts=assignment.max_attempts,
    )


def lesson_out(lesson: Lesson) -> LessonRead:
    assignment = lesson.assignment
    return LessonRead(
        id=lesson.id or 0,
        title=lesson.title,
        position=lesson.position,
        assignment=None if assignment is None else assignment_out(assignment),
    )


def course_out(course: Course) -> CourseRead:
    return CourseRead(
        id=course.id or 0,
        teacher_id=course.teacher_id,
        title=course.title,
        description=course.description,
        capacity=course.capacity,
        status=str(course.status),
        published_at=course.published_at,
        lessons=[lesson_out(lesson) for lesson in course.lessons],
    )


def enrollment_out(enrollment: Enrollment) -> EnrollmentRead:
    return EnrollmentRead(
        id=enrollment.id or 0,
        course_id=enrollment.course_id,
        student_id=enrollment.student_id,
        enrolled_at=enrollment.enrolled_at,
    )


def submission_out(submission: Submission) -> SubmissionRead:
    return SubmissionRead(
        id=submission.id or 0,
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
