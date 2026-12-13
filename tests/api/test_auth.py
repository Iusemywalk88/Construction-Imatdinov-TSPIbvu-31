from fastapi.testclient import TestClient

from tests.conftest import Accounts

PASSWORD = "strong-pass"


def test_registration_returns_profile_without_password(
    accounts: Accounts,
) -> None:
    profile = accounts.register("new@example.com")
    assert profile["email"] == "new@example.com"
    assert profile["role"] == "student"
    assert "password" not in profile


def test_duplicate_registration_conflicts(client: TestClient, accounts: Accounts) -> None:
    accounts.register("new@example.com")
    response = client.post(
        "/users",
        json={
            "full_name": "Другой",
            "email": "new@example.com",
            "password": PASSWORD,
            "role": "student",
        },
    )
    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/problem+json")


def test_login_returns_bearer_token(client: TestClient, accounts: Accounts) -> None:
    accounts.register("new@example.com")
    response = client.post("/auth/token", json={"email": "new@example.com", "password": PASSWORD})
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 900
    assert body["access_token"].count(".") == 2


def test_login_with_wrong_password_is_unauthorized(client: TestClient, accounts: Accounts) -> None:
    accounts.register("new@example.com")
    response = client.post(
        "/auth/token", json={"email": "new@example.com", "password": "wrong-password"}
    )
    assert response.status_code == 401
    assert response.json()["status"] == 401


def test_profile_requires_token(client: TestClient) -> None:
    response = client.get("/users/me")
    assert response.status_code == 401
    assert response.json()["title"] == "Unauthorized"


def test_profile_rejects_broken_token(client: TestClient) -> None:
    response = client.get("/users/me", headers={"Authorization": "Bearer not-a-token"})
    assert response.status_code == 401


def test_profile_returns_current_user(client: TestClient, student_headers: dict[str, str]) -> None:
    response = client.get("/users/me", headers=student_headers)
    assert response.status_code == 200
    assert response.json()["email"] == "student@example.com"


def test_token_is_not_issued_for_unknown_email(client: TestClient) -> None:
    response = client.post("/auth/token", json={"email": "ghost@example.com", "password": PASSWORD})
    assert response.status_code == 401


def test_student_cannot_list_users(client: TestClient, student_headers: dict[str, str]) -> None:
    response = client.get("/users", headers=student_headers)
    assert response.status_code == 403


def test_short_password_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/users",
        json={"full_name": "Короткий", "email": "short@example.com", "password": "short"},
    )
    assert response.status_code == 422


def test_unknown_email_format_is_rejected_by_domain(client: TestClient) -> None:
    response = client.post(
        "/users",
        json={
            "full_name": "Плохой адрес",
            "email": "not-an-email",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 422
    assert "email" in response.json()["detail"]
