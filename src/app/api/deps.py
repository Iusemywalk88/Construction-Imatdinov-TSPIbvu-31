from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.db.repository import (
    SqlCourseRepository,
    SqlEnrollmentRepository,
    SqlReviewRepository,
    SqlSubmissionRepository,
    SqlUserRepository,
)
from app.domain.errors import AuthenticationError
from app.domain.penalties import LatePenaltyPolicy
from app.domain.ports import (
    AccessTokens,
    Clock,
    CourseRepository,
    EnrollmentRepository,
    Notifier,
    PasswordHasher,
    ReviewRepository,
    SubmissionRepository,
    UserRepository,
)
from app.domain.score_policy import CourseScorePolicy
from app.domain.users import User
from app.services.courses import CourseService
from app.services.enrollments import EnrollmentService
from app.services.reports import ReportService
from app.services.submissions import SubmissionService
from app.services.users import UserService

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class Container:
    clock: Clock
    passwords: PasswordHasher
    tokens: AccessTokens
    notifier: Notifier
    penalty: LatePenaltyPolicy
    scores: CourseScorePolicy


def container(request: Request) -> Container:
    value: Container = request.app.state.container
    return value


def get_settings(request: Request) -> Settings:
    value: Settings = request.app.state.settings
    return value


def get_session(request: Request) -> Iterator[Session]:
    factory: sessionmaker[Session] = request.app.state.session_factory
    with factory.begin() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
ContainerDep = Annotated[Container, Depends(container)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_users(session: SessionDep) -> UserRepository:
    return SqlUserRepository(session)


def get_courses(session: SessionDep) -> CourseRepository:
    return SqlCourseRepository(session)


def get_enrollments(session: SessionDep) -> EnrollmentRepository:
    return SqlEnrollmentRepository(session)


def get_submissions(session: SessionDep) -> SubmissionRepository:
    return SqlSubmissionRepository(session)


def get_reviews(session: SessionDep) -> ReviewRepository:
    return SqlReviewRepository(session)


UsersDep = Annotated[UserRepository, Depends(get_users)]
CoursesDep = Annotated[CourseRepository, Depends(get_courses)]
EnrollmentsDep = Annotated[EnrollmentRepository, Depends(get_enrollments)]
SubmissionsDep = Annotated[SubmissionRepository, Depends(get_submissions)]
ReviewsDep = Annotated[ReviewRepository, Depends(get_reviews)]


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    users: UsersDep,
    box: ContainerDep,
) -> User:
    if credentials is None:
        raise AuthenticationError("Требуется заголовок Authorization с токеном")
    subject = box.tokens.subject(credentials.credentials)
    if subject is None:
        raise AuthenticationError("Токен недействителен или истёк")
    user = users.get(subject)
    if user is None:
        raise AuthenticationError("Пользователь из токена не найден")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_tokens(box: ContainerDep) -> AccessTokens:
    return box.tokens


def get_user_service(users: UsersDep, box: ContainerDep) -> UserService:
    return UserService(users, box.passwords, box.clock)


def get_course_service(courses: CoursesDep, box: ContainerDep) -> CourseService:
    return CourseService(courses, box.clock)


def get_enrollment_service(
    courses: CoursesDep, enrollments: EnrollmentsDep, box: ContainerDep
) -> EnrollmentService:
    return EnrollmentService(courses, enrollments, box.clock, box.notifier)


def get_submission_service(
    courses: CoursesDep,
    enrollments: EnrollmentsDep,
    submissions: SubmissionsDep,
    users: UsersDep,
    box: ContainerDep,
) -> SubmissionService:
    return SubmissionService(
        courses, enrollments, submissions, users, box.clock, box.penalty, box.notifier
    )


def get_report_service(
    courses: CoursesDep, submissions: SubmissionsDep, users: UsersDep, box: ContainerDep
) -> ReportService:
    return ReportService(courses, submissions, users, box.scores)


UserServiceDep = Annotated[UserService, Depends(get_user_service)]
TokensDep = Annotated[AccessTokens, Depends(get_tokens)]
CourseServiceDep = Annotated[CourseService, Depends(get_course_service)]
EnrollmentServiceDep = Annotated[EnrollmentService, Depends(get_enrollment_service)]
SubmissionServiceDep = Annotated[SubmissionService, Depends(get_submission_service)]
ReportServiceDep = Annotated[ReportService, Depends(get_report_service)]
