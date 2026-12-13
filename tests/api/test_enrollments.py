from fastapi.testclient import TestClient

from tests.conftest import Accounts


def test_student_enrollment(
    client: TestClient, student_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    response = client.post(
        "/enrollments",
        json={"course_id": published_course["course_id"]},
        headers=student_headers,
    )
    assert response.status_code == 201
    profile = client.get("/users/me", headers=student_headers).json()
    assert response.json()["student_id"] == profile["id"]


def test_duplicate_enrollment_conflicts(
    client: TestClient, student_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    payload = {"course_id": published_course["course_id"]}
    client.post("/enrollments", json=payload, headers=student_headers)
    second = client.post("/enrollments", json=payload, headers=student_headers)
    assert second.status_code == 409


def test_enrollment_into_draft_course_conflicts(
    client: TestClient, teacher_headers: dict[str, str], student_headers: dict[str, str]
) -> None:
    created = client.post("/courses", json={"title": "Черновик"}, headers=teacher_headers)
    response = client.post(
        "/enrollments",
        json={"course_id": created.json()["id"]},
        headers=student_headers,
    )
    assert response.status_code == 409


def test_full_course_rejects_new_student(
    client: TestClient, accounts: Accounts, published_course: dict[str, int]
) -> None:
    second = accounts.headers("second@example.com")
    third = accounts.headers("third@example.com")
    late = accounts.headers("late@example.com")
    payload = {"course_id": published_course["course_id"]}
    assert client.post("/enrollments", json=payload, headers=second).status_code == 201
    assert client.post("/enrollments", json=payload, headers=third).status_code == 201
    assert client.post("/enrollments", json=payload, headers=late).status_code == 409


def test_student_lists_only_own_enrollments(
    client: TestClient, student_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    client.post(
        "/enrollments",
        json={"course_id": published_course["course_id"]},
        headers=student_headers,
    )
    response = client.get("/enrollments", headers=student_headers)
    assert response.status_code == 200
    assert response.json()["total"] == 1


def test_enrollment_by_id_is_visible_to_owner(
    client: TestClient, student_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    created = client.post(
        "/enrollments",
        json={"course_id": published_course["course_id"]},
        headers=student_headers,
    )
    enrollment_id = created.json()["id"]
    assert client.get(f"/enrollments/{enrollment_id}", headers=student_headers).status_code == 200


def test_enrollment_is_hidden_from_other_student(
    client: TestClient,
    accounts: Accounts,
    student_headers: dict[str, str],
    published_course: dict[str, int],
) -> None:
    created = client.post(
        "/enrollments",
        json={"course_id": published_course["course_id"]},
        headers=student_headers,
    )
    other = accounts.headers("other@example.com")
    response = client.get(f"/enrollments/{created.json()['id']}", headers=other)
    assert response.status_code == 403
