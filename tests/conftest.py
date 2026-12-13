from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.adapters.clock import ManualClock
from app.adapters.memory import (
    InMemoryCourseRepository,
    InMemoryEnrollmentRepository,
    InMemoryReviewRepository,
    InMemorySubmissionRepository,
    InMemoryUserRepository,
)
from app.adapters.notifications import RecordingNotifier
from app.api.main import create_app
from app.config import Settings
from app.db.base import Base
from app.domain.course_builder import AssignmentDraft, CourseDraft, LessonDraft
from app.domain.courses import Course
from app.domain.penalties import DailyPercentPenalty
from app.domain.score_policy import WeightedScorePolicy
from app.domain.users import Role, User
from app.services.courses import CourseService
from app.services.enrollments import EnrollmentService
from app.services.reports import ReportService
from app.services.submissions import SubmissionService
from app.services.users import UserService

MOMENT = datetime(2026, 9, 1, 9, 0, tzinfo=UTC)
DEADLINE = datetime(2026, 9, 10, 12, 0, tzinfo=UTC)
API_DEADLINE = datetime(2030, 1, 10, 12, 0, tzinfo=UTC)
API_PASSWORD = "strong-pass"


class FastPasswordHasher:
    def hash(self, password: str) -> str:
        return f"scrypt-test${password[::-1]}"

    def verify(self, password_hash: str, password: str) -> bool:
        return password_hash == self.hash(password)


@pytest.fixture
def app(tmp_path: Path) -> Iterator[FastAPI]:
    instance = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'test.db'}"))
    Base.metadata.create_all(instance.state.engine)
    yield instance
    instance.state.engine.dispose()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@dataclass(frozen=True, slots=True)
class Accounts:
    client: TestClient

    def register(self, email: str, role: str = "student") -> dict[str, object]:
        response = self.client.post(
            "/users",
            json={
                "full_name": "Тест Пользователь",
                "email": email,
                "password": API_PASSWORD,
                "role": role,
            },
        )
        assert response.status_code == 201, response.text
        payload: dict[str, object] = response.json()
        return payload

    def headers(self, email: str, role: str = "student") -> dict[str, str]:
        self.register(email, role)
        response = self.client.post("/auth/token", json={"email": email, "password": API_PASSWORD})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def accounts(client: TestClient) -> Accounts:
    return Accounts(client)


@pytest.fixture
def teacher_headers(accounts: Accounts) -> dict[str, str]:
    return accounts.headers("teacher@example.com", "teacher")


@pytest.fixture
def student_headers(accounts: Accounts) -> dict[str, str]:
    return accounts.headers("student@example.com")


@pytest.fixture
def course_payload() -> dict[str, object]:
    return {
        "title": "Основы Python",
        "description": "Курс для начинающих",
        "capacity": 2,
        "lessons": [
            {
                "title": "Введение",
                "assignment": {
                    "title": "Эссе",
                    "deadline": API_DEADLINE.isoformat(),
                    "max_score": 10,
                    "max_attempts": 3,
                },
            }
        ],
    }


@pytest.fixture
def published_course(
    client: TestClient,
    teacher_headers: dict[str, str],
    course_payload: dict[str, object],
) -> dict[str, int]:
    created = client.post("/courses", json=course_payload, headers=teacher_headers)
    assert created.status_code == 201, created.text
    body = created.json()
    course_id = int(body["id"])
    published = client.post(f"/courses/{course_id}/publish", headers=teacher_headers)
    assert published.status_code == 200, published.text
    return {"course_id": course_id, "assignment_id": int(body["lessons"][0]["assignment"]["id"])}


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock(MOMENT)


@pytest.fixture
def passwords() -> FastPasswordHasher:
    return FastPasswordHasher()


@pytest.fixture
def users() -> InMemoryUserRepository:
    return InMemoryUserRepository()


@pytest.fixture
def courses() -> InMemoryCourseRepository:
    return InMemoryCourseRepository()


@pytest.fixture
def enrollments() -> InMemoryEnrollmentRepository:
    return InMemoryEnrollmentRepository()


@pytest.fixture
def submissions() -> InMemorySubmissionRepository:
    return InMemorySubmissionRepository()


@pytest.fixture
def reviews() -> InMemoryReviewRepository:
    return InMemoryReviewRepository()


@pytest.fixture
def notifier() -> RecordingNotifier:
    return RecordingNotifier()


@pytest.fixture
def user_service(
    users: InMemoryUserRepository, passwords: FastPasswordHasher, clock: ManualClock
) -> UserService:
    return UserService(users, passwords, clock)


@pytest.fixture
def course_service(courses: InMemoryCourseRepository, clock: ManualClock) -> CourseService:
    return CourseService(courses, clock)


@pytest.fixture
def enrollment_service(
    courses: InMemoryCourseRepository,
    enrollments: InMemoryEnrollmentRepository,
    clock: ManualClock,
    notifier: RecordingNotifier,
) -> EnrollmentService:
    return EnrollmentService(courses, enrollments, clock, notifier)


@pytest.fixture
def submission_service(
    courses: InMemoryCourseRepository,
    enrollments: InMemoryEnrollmentRepository,
    submissions: InMemorySubmissionRepository,
    users: InMemoryUserRepository,
    clock: ManualClock,
    notifier: RecordingNotifier,
) -> SubmissionService:
    return SubmissionService(
        courses, enrollments, submissions, users, clock, DailyPercentPenalty(10), notifier
    )


@pytest.fixture
def report_service(
    courses: InMemoryCourseRepository,
    submissions: InMemorySubmissionRepository,
    users: InMemoryUserRepository,
) -> ReportService:
    return ReportService(courses, submissions, users, WeightedScorePolicy())


@pytest.fixture
def teacher(user_service: UserService) -> User:
    return user_service.register(
        "Мария Петрова", "teacher@example.com", "teacher-pass", Role.TEACHER
    )


@pytest.fixture
def student(user_service: UserService) -> User:
    return user_service.register("Иван Иванов", "student@example.com", "student-pass", Role.STUDENT)


@pytest.fixture
def second_student(user_service: UserService) -> User:
    return user_service.register("Пётр Петров", "petr@example.com", "student-pass", Role.STUDENT)


@pytest.fixture
def course(course_service: CourseService, teacher: User) -> Course:
    assert teacher.id is not None
    draft = CourseDraft(
        title="Основы Python",
        teacher_id=teacher.id,
        description="Курс для начинающих",
        capacity=2,
        lessons=(
            LessonDraft(
                title="Введение",
                assignment=AssignmentDraft(
                    title="Эссе о Python",
                    deadline=DEADLINE,
                    max_score=10,
                    max_attempts=3,
                ),
            ),
        ),
    )
    created = course_service.create(teacher, draft)
    return course_service.publish(teacher, created.id or 0)
