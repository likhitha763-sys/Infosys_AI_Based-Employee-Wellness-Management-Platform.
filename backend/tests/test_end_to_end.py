"""End-to-end pytest tests: a user's journey through the real API and emotion model.

Run from the project folder:
    python -m pytest backend/tests/test_end_to_end.py -v

These tests use the real fine-tuned emotion model (the first test loads it, so it
takes a few seconds). Each test gets its own empty in-memory database, so the real
moodmentor.db is never touched.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.database import Base, get_db
from backend.app.main import app

PASSWORD = "GoodPass123"
HAPPY = "I am very happy today. Everything is going well!"
SAD = "I feel very sad and disappointed today."


@pytest.fixture
def client(monkeypatch):
    """A test client with a fresh in-memory database."""
    monkeypatch.setenv("SECRET_KEY", "t" * 64)
    monkeypatch.delenv("EMOTION_ENABLED", raising=False)  # use the real emotion model
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def headers(client):
    """Register and log in one user. Returns the Authorization header."""
    body = {"full_name": "Journey", "email": "journey@example.com", "password": PASSWORD}
    assert client.post("/api/auth/register", json=body).status_code == 201
    login = client.post(
        "/api/auth/login", json={"email": body["email"], "password": PASSWORD}
    )
    assert login.status_code == 200
    return {"Authorization": "Bearer " + login.json()["access_token"]}


def history_total(client, headers):
    return client.get("/api/history", headers=headers).json()["total"]


# --- input -> sentiment + emotion -> saved entry ----------------------------


def test_happy_entry_is_read_as_joy(client, headers):
    response = client.post("/api/analyze", json={"text": HAPPY}, headers=headers)
    result = response.json()

    assert response.status_code == 200
    assert result["sentiment"] == "Positive"
    assert result["predicted_emotion"] == "joy"
    assert result["emotion_confidence"] > 0.5


def test_sad_entry_is_read_as_sadness(client, headers):
    response = client.post("/api/analyze", json={"text": SAD}, headers=headers)
    result = response.json()

    assert response.status_code == 200
    assert result["sentiment"] == "Negative"
    assert result["predicted_emotion"] == "sadness"


def test_analysed_entry_is_saved_in_history(client, headers):
    client.post("/api/analyze", json={"text": HAPPY}, headers=headers)

    history = client.get("/api/history", headers=headers).json()

    assert history["total"] == 1
    assert history["items"][0]["original_text"] == HAPPY
    assert history["items"][0]["predicted_emotion"] == "joy"


def test_batch_of_three_entries_is_saved(client, headers):
    texts = [HAPPY, SAD, "The meeting starts at 10 AM tomorrow."]

    response = client.post("/api/analyze/batch", json={"texts": texts}, headers=headers)

    assert response.status_code == 200
    assert response.json()["count"] == 3
    assert history_total(client, headers) == 3


# --- privacy choices -------------------------------------------------------


def test_save_false_stores_nothing(client, headers):
    response = client.post(
        "/api/analyze?save=false", json={"text": HAPPY}, headers=headers
    )

    assert response.status_code == 200
    assert response.json()["analysis_id"] is None
    assert history_total(client, headers) == 0


def test_deleting_history_removes_every_entry(client, headers):
    client.post("/api/analyze", json={"text": HAPPY}, headers=headers)
    client.post("/api/analyze", json={"text": SAD}, headers=headers)

    deleted = client.delete("/api/history", headers=headers)

    assert deleted.json() == {"deleted": 2}
    assert history_total(client, headers) == 0


# --- one error case with a recovery path ------------------------------------


def test_empty_entry_is_refused_and_saves_nothing(client, headers):
    response = client.post("/api/analyze", json={"text": "   "}, headers=headers)

    assert response.status_code == 400
    assert history_total(client, headers) == 0


def test_app_recovers_after_an_empty_entry(client, headers):
    client.post("/api/analyze", json={"text": ""}, headers=headers)  # the error

    response = client.post("/api/analyze", json={"text": HAPPY}, headers=headers)

    assert response.status_code == 200
    assert history_total(client, headers) == 1