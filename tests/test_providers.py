import os
import pytest

os.environ["API_KEY"] = "test-key"
os.environ["DATABASE_URL"] = "sqlite:///./test_wellness.db"

from fastapi.testclient import TestClient
from app.main import app
from app.database import init_db

HEADERS = {"X-API-Key": "test-key"}


@pytest.fixture(autouse=True)
def setup_and_cleanup():
    init_db()
    yield
    if os.path.exists("test_wellness.db"):
        os.remove("test_wellness.db")


client = TestClient(app)


def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_create_provider():
    resp = client.post("/api/providers", json={
        "name": "Jane Doe",
        "email": "jane@example.com",
        "bio": "Licensed therapist specializing in CBT",
        "services": ["Individual Therapy", "CBT"],
        "certifications": ["LCSW"],
    }, headers=HEADERS)
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "Jane Doe"
    assert data["classification_status"] == "pending"


def test_create_duplicate_email():
    client.post("/api/providers", json={
        "name": "Jane Doe",
        "email": "dupe@example.com",
        "bio": "Therapist",
    }, headers=HEADERS)
    resp = client.post("/api/providers", json={
        "name": "Jane Copy",
        "email": "dupe@example.com",
        "bio": "Also a therapist",
    }, headers=HEADERS)
    assert resp.status_code == 409


def test_list_providers():
    client.post("/api/providers", json={
        "name": "Test Provider",
        "email": "list@example.com",
    }, headers=HEADERS)
    resp = client.get("/api/providers", headers=HEADERS)
    assert resp.status_code == 200
    assert len(resp.json()) >= 1


def test_get_provider_not_found():
    resp = client.get("/api/providers/9999", headers=HEADERS)
    assert resp.status_code == 404


def test_update_provider():
    create = client.post("/api/providers", json={
        "name": "Update Me",
        "email": "update@example.com",
    }, headers=HEADERS)
    pid = create.json()["id"]
    resp = client.put(f"/api/providers/{pid}", json={
        "bio": "Updated bio",
    }, headers=HEADERS)
    assert resp.status_code == 200
    assert resp.json()["bio"] == "Updated bio"


def test_update_empty_body():
    create = client.post("/api/providers", json={
        "name": "No Update",
        "email": "noupdate@example.com",
    }, headers=HEADERS)
    pid = create.json()["id"]
    resp = client.put(f"/api/providers/{pid}", json={}, headers=HEADERS)
    assert resp.status_code == 400


def test_delete_provider():
    create = client.post("/api/providers", json={
        "name": "Delete Me",
        "email": "delete@example.com",
    }, headers=HEADERS)
    pid = create.json()["id"]
    resp = client.delete(f"/api/providers/{pid}", headers=HEADERS)
    assert resp.status_code == 204
    resp = client.get(f"/api/providers/{pid}", headers=HEADERS)
    assert resp.status_code == 404


def test_auth_missing():
    resp = client.get("/api/providers")
    assert resp.status_code == 401
    assert "Missing" in resp.json()["detail"]


def test_auth_invalid():
    resp = client.get("/api/providers", headers={"X-API-Key": "wrong-key"})
    assert resp.status_code == 401
    assert "Invalid" in resp.json()["detail"]


def test_validation_empty_name():
    resp = client.post("/api/providers", json={
        "name": "",
        "email": "bad@example.com",
    }, headers=HEADERS)
    assert resp.status_code == 422
