from fastapi.testclient import TestClient


def test_health_reports_database(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_unknown_path_returns_error(client: TestClient) -> None:
    response = client.get("/no-such-resource")
    assert response.status_code == 404
