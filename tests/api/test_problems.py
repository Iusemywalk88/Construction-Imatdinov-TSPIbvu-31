from fastapi.testclient import TestClient

from tests.conftest import Accounts

PROBLEM_FIELDS = ("type", "title", "status")


def test_missing_route_returns_problem_json(client: TestClient) -> None:
    response = client.get("/no-such-resource")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert set(PROBLEM_FIELDS) <= set(body)
    assert body["status"] == 404
    assert body["instance"] == "/no-such-resource"


def test_validation_error_returns_problem_json(client: TestClient) -> None:
    response = client.get("/courses", params={"limit": "not-a-number"})
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 422
    assert body["title"] == "Unprocessable Content"


def test_domain_error_exposes_reason(client: TestClient, accounts: Accounts) -> None:
    accounts.register("dup@example.com")
    response = client.post(
        "/users",
        json={
            "full_name": "Дубль",
            "email": "dup@example.com",
            "password": "strong-pass",
        },
    )
    assert response.status_code == 409
    assert "уже зарегистрирован" in response.json()["detail"]


def test_openapi_documents_problem_content(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    content_types = {
        media
        for path in schema["paths"].values()
        for operation in path.values()
        for response in operation.get("responses", {}).values()
        for media in response.get("content", {})
    }
    assert "application/problem+json" in content_types


def test_openapi_documents_create_and_validation(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    operation = schema["paths"]["/courses"]["post"]
    assert "400" in operation["responses"]
    assert "422" in operation["responses"]


def test_unknown_method_keeps_allow_header(client: TestClient) -> None:
    response = client.request("TRACE", "/courses")
    assert response.status_code == 405
    assert response.headers["allow"]
    assert response.headers["content-type"].startswith("application/problem+json")
