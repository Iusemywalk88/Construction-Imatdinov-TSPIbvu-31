from fastapi.testclient import TestClient

from tests.conftest import Accounts


def test_course_list_is_public(client: TestClient, published_course: dict[str, int]) -> None:
    response = client.get("/courses")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["limit"] == 20
    assert body["items"][0]["status"] == "published"


def test_courses_are_paginated(client: TestClient, published_course: dict[str, int]) -> None:
    first = client.get("/courses", params={"limit": 1, "offset": 0})
    second = client.get("/courses", params={"limit": 1, "offset": 1})
    assert len(first.json()["items"]) == 1
    assert second.json()["items"] == []


def test_page_size_limit_is_enforced(client: TestClient) -> None:
    response = client.get("/courses", params={"limit": 101})
    assert response.status_code == 422


def test_negative_offset_is_rejected(client: TestClient) -> None:
    assert client.get("/courses", params={"offset": -1}).status_code == 422


def test_course_requires_teacher_role(
    client: TestClient, student_headers: dict[str, str], course_payload: dict[str, object]
) -> None:
    response = client.post("/courses", json=course_payload, headers=student_headers)
    assert response.status_code == 403


def test_course_creation_requires_token(
    client: TestClient, course_payload: dict[str, object]
) -> None:
    assert client.post("/courses", json=course_payload).status_code == 401


def test_published_course_is_readable(client: TestClient, published_course: dict[str, int]) -> None:
    response = client.get(f"/courses/{published_course['course_id']}")
    assert response.status_code == 200
    body = response.json()
    assert body["lessons"][0]["assignment"]["max_score"] == 10
    assert body["published_at"] is not None


def test_missing_course_is_not_found(client: TestClient) -> None:
    response = client.get("/courses/999")
    assert response.status_code == 404
    assert response.json()["status"] == 404


def test_publish_without_assignment_conflicts(
    client: TestClient, teacher_headers: dict[str, str]
) -> None:
    created = client.post(
        "/courses",
        json={"title": "Пустой курс", "lessons": [{"title": "Урок"}]},
        headers=teacher_headers,
    )
    course_id = created.json()["id"]
    response = client.post(f"/courses/{course_id}/publish", headers=teacher_headers)
    assert response.status_code == 409


def test_mine_returns_only_own_courses(
    client: TestClient,
    accounts: Accounts,
    teacher_headers: dict[str, str],
    student_headers: dict[str, str],
    published_course: dict[str, int],
) -> None:
    stranger = accounts.headers("second-teacher@example.com", "teacher")
    assert client.get("/courses/mine", headers=teacher_headers).json()["total"] == 1
    assert client.get("/courses/mine", headers=stranger).json()["total"] == 0
    assert client.get("/courses/mine", headers=student_headers).status_code == 403


def test_text_report_for_own_course(
    client: TestClient, teacher_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    response = client.get(
        f"/courses/{published_course['course_id']}/report",
        params={"report_format": "text"},
        headers=teacher_headers,
    )
    assert response.status_code == 200
    assert response.json()["content"].startswith("Онлайн-курсы: отчёт по курсу")


def test_csv_report_for_own_course(
    client: TestClient, teacher_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    response = client.get(
        f"/courses/{published_course['course_id']}/report",
        params={"report_format": "csv"},
        headers=teacher_headers,
    )
    assert response.json()["content"].startswith("student,attempts,score,max,status,penalty")


def test_report_rejects_unknown_format(
    client: TestClient, teacher_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    response = client.get(
        f"/courses/{published_course['course_id']}/report",
        params={"report_format": "xlsx"},
        headers=teacher_headers,
    )
    assert response.status_code == 422


def test_foreign_teacher_cannot_read_report(
    client: TestClient, accounts: Accounts, published_course: dict[str, int]
) -> None:
    stranger = accounts.headers("stranger@example.com", "teacher")
    response = client.get(f"/courses/{published_course['course_id']}/report", headers=stranger)
    assert response.status_code == 403


def test_archived_course_is_not_enrollable(
    client: TestClient,
    accounts: Accounts,
    teacher_headers: dict[str, str],
    published_course: dict[str, int],
) -> None:
    client.post(f"/courses/{published_course['course_id']}/archive", headers=teacher_headers)
    student = accounts.headers("late@example.com")
    response = client.post(
        "/enrollments",
        json={"course_id": published_course["course_id"]},
        headers=student,
    )
    assert response.status_code == 409
