from fastapi.testclient import TestClient

from tests.conftest import Accounts


def submit(
    client: TestClient, headers: dict[str, str], assignment_id: int, content: str = "Ответ"
) -> dict[str, object]:
    response = client.post(
        "/submissions",
        json={"assignment_id": assignment_id, "content": content},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    payload: dict[str, object] = response.json()
    return payload


def enrolled(
    client: TestClient, student_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    client.post(
        "/enrollments",
        json={"course_id": published_course["course_id"]},
        headers=student_headers,
    )


def test_submission_requires_enrollment(
    client: TestClient, student_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    response = client.post(
        "/submissions",
        json={"assignment_id": published_course["assignment_id"], "content": "Ответ"},
        headers=student_headers,
    )
    assert response.status_code == 409


def test_enrolled_student_submits_solution(
    client: TestClient, student_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    enrolled(client, student_headers, published_course)
    body = submit(client, student_headers, published_course["assignment_id"])
    assert body["attempt_no"] == 1
    assert body["status"] == "submitted"
    assert body["penalty_percent"] == 0


def test_teacher_cannot_submit(
    client: TestClient, teacher_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    response = client.post(
        "/submissions",
        json={"assignment_id": published_course["assignment_id"], "content": "Ответ"},
        headers=teacher_headers,
    )
    assert response.status_code == 409


def test_attempt_limit_is_enforced(
    client: TestClient, student_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    enrolled(client, student_headers, published_course)
    for attempt in range(1, 4):
        created = submit(client, student_headers, published_course["assignment_id"])
        assert created["attempt_no"] == attempt
    response = client.post(
        "/submissions",
        json={"assignment_id": published_course["assignment_id"], "content": "Ещё"},
        headers=student_headers,
    )
    assert response.status_code == 409


def test_review_and_grade_flow(
    client: TestClient,
    student_headers: dict[str, str],
    teacher_headers: dict[str, str],
    published_course: dict[str, int],
) -> None:
    enrolled(client, student_headers, published_course)
    submission = submit(client, student_headers, published_course["assignment_id"])
    submission_id = submission["id"]
    reviewed = client.post(f"/submissions/{submission_id}/review", headers=teacher_headers)
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "under_review"
    graded = client.post(
        f"/submissions/{submission_id}/grade",
        json={"score": 9, "comment": "Хорошо"},
        headers=teacher_headers,
    )
    assert graded.status_code == 200
    assert graded.json()["status"] == "graded"
    assert graded.json()["score"] == 9


def test_grade_above_maximum_is_rejected(
    client: TestClient,
    student_headers: dict[str, str],
    teacher_headers: dict[str, str],
    published_course: dict[str, int],
) -> None:
    enrolled(client, student_headers, published_course)
    submission = submit(client, student_headers, published_course["assignment_id"])
    client.post(f"/submissions/{submission['id']}/review", headers=teacher_headers)
    response = client.post(
        f"/submissions/{submission['id']}/grade",
        json={"score": 11},
        headers=teacher_headers,
    )
    assert response.status_code == 422


def test_student_cannot_grade(
    client: TestClient, student_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    enrolled(client, student_headers, published_course)
    submission = submit(client, student_headers, published_course["assignment_id"])
    response = client.post(
        f"/submissions/{submission['id']}/grade",
        json={"score": 5},
        headers=student_headers,
    )
    assert response.status_code == 403


def test_return_for_revision(
    client: TestClient,
    student_headers: dict[str, str],
    teacher_headers: dict[str, str],
    published_course: dict[str, int],
) -> None:
    enrolled(client, student_headers, published_course)
    submission = submit(client, student_headers, published_course["assignment_id"])
    client.post(f"/submissions/{submission['id']}/review", headers=teacher_headers)
    response = client.post(
        f"/submissions/{submission['id']}/return",
        json={"comment": "Нужны примеры"},
        headers=teacher_headers,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "returned"
    assert response.json()["feedback"] == "Нужны примеры"


def test_student_sees_only_own_submissions(
    client: TestClient,
    accounts: Accounts,
    student_headers: dict[str, str],
    published_course: dict[str, int],
) -> None:
    enrolled(client, student_headers, published_course)
    submit(client, student_headers, published_course["assignment_id"])
    other = accounts.headers("other@example.com")
    assert client.get("/submissions", headers=student_headers).json()["total"] == 1
    assert client.get("/submissions", headers=other).json()["total"] == 0


def test_other_student_cannot_read_submission(
    client: TestClient,
    accounts: Accounts,
    student_headers: dict[str, str],
    published_course: dict[str, int],
) -> None:
    enrolled(client, student_headers, published_course)
    submission = submit(client, student_headers, published_course["assignment_id"])
    other = accounts.headers("other@example.com")
    assert client.get(f"/submissions/{submission['id']}", headers=other).status_code == 403


def test_course_submissions_use_cursor(
    client: TestClient,
    student_headers: dict[str, str],
    teacher_headers: dict[str, str],
    published_course: dict[str, int],
) -> None:
    enrolled(client, student_headers, published_course)
    submit(client, student_headers, published_course["assignment_id"])
    submit(client, student_headers, published_course["assignment_id"])
    first = client.get(
        f"/courses/{published_course['course_id']}/submissions",
        params={"limit": 1},
        headers=teacher_headers,
    )
    assert first.status_code == 200
    body = first.json()
    assert len(body["items"]) == 1
    assert body["next_cursor"] == body["items"][0]["id"]
    second = client.get(
        f"/courses/{published_course['course_id']}/submissions",
        params={"limit": 1, "cursor": body["next_cursor"]},
        headers=teacher_headers,
    )
    assert second.json()["items"][0]["id"] != body["items"][0]["id"]


def test_empty_content_is_rejected(
    client: TestClient, student_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    enrolled(client, student_headers, published_course)
    response = client.post(
        "/submissions",
        json={"assignment_id": published_course["assignment_id"], "content": "   "},
        headers=student_headers,
    )
    assert response.status_code == 422


def test_submission_list_filters_by_assignment(
    client: TestClient, student_headers: dict[str, str], published_course: dict[str, int]
) -> None:
    enrolled(client, student_headers, published_course)
    submit(client, student_headers, published_course["assignment_id"])
    found = client.get(
        "/submissions",
        params={"assignment_id": published_course["assignment_id"]},
        headers=student_headers,
    )
    missing = client.get("/submissions", params={"assignment_id": 999}, headers=student_headers)
    assert found.json()["total"] == 1
    assert missing.json()["total"] == 0
