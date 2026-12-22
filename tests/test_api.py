import pytest
from fastapi.testclient import TestClient

from ntp_status_page.api.app import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_time_endpoint(client):
    response = client.get("/api/v1/time")
    assert response.status_code == 200
    data = response.json()
    assert "host" in data
    assert "hostname" in data["host"]
    assert "time_seconds" in data
    assert "time_iso" in data


def test_status_endpoint(client):
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    data = response.json()
    assert "host" in data
    assert "status" in data
    # We might not have a status immediately depending on how fast the backend runs,
    # but the shape is verified by the schema.


def test_history_endpoint(client):
    response = client.get("/api/v1/history")
    assert response.status_code == 200
    data = response.json()
    assert "host" in data
    assert "history" in data
    assert isinstance(data["history"], list)
