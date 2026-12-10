"""Pytest tests for searching and filtering a user's history.

    python -m pytest backend/tests/test_history_filters.py -v

Entries are inserted straight into a fresh in-memory database, so the dates and
emotions are exact and no emotion model is needed. The real moodmentor.db is
never touched.
"""

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app import models
from backend.app.database import Base, get_db
from backend.app.main import app

PASSWORD = "GoodPass123"

EXAM_STRESS = "Exam stress is high today"
EXAM_RESULTS = "Happy after my EXAM results"
PARK = "Walked in the park"
PERCENT = "I scored 100% in the quiz"
SAD = "Feeling sad and alone"


@pytest.fixture
def session_factory(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "t" * 64)
    monkeypatch.setenv("EMOTION_ENABLED", "false")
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
    yield factory
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def client(session_factory):
    return TestClient(app)


def make_user(client, email):
    """Register and log in. Returns (headers, user_id)."""
    body = {"full_name": "Test", "email": email, "password": PASSWORD}
    client.post("/api/auth/register", json=body)
    login = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    return headers, client.get("/api/auth/me", headers=headers).json()["id"]


def add_entry(session_factory, user_id, text, sentiment, emotion, day):
    """Insert one saved entry with an exact date (year, month, day)."""
    db = session_factory()
    db.add(
        models.Analysis(
            user_id=user_id,
            original_text=text,
            processed_text=text.lower(),
            positive_score=0.5,
            negative_score=0.1,
            neutral_score=0.4,
            compound_score=0.3,
            sentiment=sentiment,
            predicted_emotion=emotion,
            emotion_confidence=0.9 if emotion else None,
            created_at=datetime(*day, 12, 0, tzinfo=timezone.utc),
        )
    )
    db.commit()
    db.close()


@pytest.fixture
def journal(client, session_factory):
    """One user with five entries on known days."""
    headers, user_id = make_user(client, "alice@example.com")
    add_entry(session_factory, user_id, EXAM_STRESS, "Negative", "fear", (2026, 12, 1))
    add_entry(session_factory, user_id, EXAM_RESULTS, "Positive", "joy", (2026, 12, 5))
    add_entry(session_factory, user_id, PARK, "Neutral", "neutral", (2026, 12, 5))
    add_entry(session_factory, user_id, PERCENT, "Positive", "joy", (2026, 12, 9))
    add_entry(session_factory, user_id, SAD, "Negative", "sadness", (2026, 12, 9))
    return headers


def found(client, headers, **params):
    """The set of entry texts the history route returns for these filters."""
    response = client.get("/api/history", params=params, headers=headers)
    assert response.status_code == 200
    return {item["original_text"] for item in response.json()["items"]}


# --- search ------------------------------------------------------------------


def test_no_filters_returns_everything(client, journal):
    response = client.get("/api/history", headers=journal)
    assert response.json()["total"] == 5
    assert len(response.json()["items"]) == 5


def test_search_is_case_insensitive(client, journal):
    assert found(client, journal, q="exam") == {EXAM_STRESS, EXAM_RESULTS}


def test_search_treats_percent_literally(client, journal):
    assert found(client, journal, q="%") == {PERCENT}


def test_search_treats_underscore_literally(client, journal):
    assert found(client, journal, q="_") == set()


def test_blank_search_is_ignored(client, journal):
    assert len(found(client, journal, q="   ")) == 5


# --- filters -----------------------------------------------------------------


def test_sentiment_filter(client, journal):
    assert found(client, journal, sentiment="Negative") == {EXAM_STRESS, SAD}


def test_emotion_filter(client, journal):
    assert found(client, journal, emotion="joy") == {EXAM_RESULTS, PERCENT}


def test_date_range_is_inclusive(client, journal):
    assert found(client, journal, date_from="2026-12-02", date_to="2026-12-06") == {
        EXAM_RESULTS,
        PARK,
    }
    assert found(client, journal, date_to="2026-12-01") == {EXAM_STRESS}  # end day included
    assert found(client, journal, date_from="2026-12-09") == {PERCENT, SAD}


def test_filters_combine(client, journal):
    assert found(client, journal, q="exam", sentiment="Positive") == {EXAM_RESULTS}
    assert found(
        client, journal, q="exam", sentiment="Positive", emotion="joy", date_from="2026-12-05"
    ) == {EXAM_RESULTS}
    assert found(client, journal, q="exam", emotion="sadness") == set()


def test_total_counts_matches_not_the_page(client, journal):
    response = client.get(
        "/api/history", params={"sentiment": "Negative", "limit": 1}, headers=journal
    )
    assert response.json()["total"] == 2
    assert len(response.json()["items"]) == 1


# --- privacy -------------------------------------------------------------------


def test_search_never_reaches_other_users_entries(client, session_factory, journal):
    bob, bob_id = make_user(client, "bob@example.com")
    add_entry(session_factory, bob_id, "Bob's exam secret", "Negative", "fear", (2026, 12, 5))

    assert found(client, journal, q="exam") == {EXAM_STRESS, EXAM_RESULTS}
    assert found(client, bob, q="exam") == {"Bob's exam secret"}
    assert client.get("/api/history", headers=journal).json()["total"] == 5


def test_filters_need_login(client):
    assert client.get("/api/history", params={"q": "exam"}).status_code == 401
    assert client.get("/api/history/export", params={"q": "exam"}).status_code == 401


# --- bad input ------------------------------------------------------------------


def test_start_date_after_end_date_is_refused(client, journal):
    response = client.get(
        "/api/history",
        params={"date_from": "2026-12-09", "date_to": "2026-12-01"},
        headers=journal,
    )
    assert response.status_code == 400


@pytest.mark.parametrize(
    "params",
    [{"sentiment": "Happy"}, {"q": "x" * 101}],
    ids=["unknown sentiment", "search too long"],
)
def test_invalid_filter_values_are_refused(client, journal, params):
    assert client.get("/api/history", params=params, headers=journal).status_code == 422


# --- export ---------------------------------------------------------------------


def test_export_respects_filters(client, journal):
    everything = client.get("/api/history/export", headers=journal).json()
    negative = client.get(
        "/api/history/export", params={"sentiment": "Negative"}, headers=journal
    ).json()

    assert everything["total"] == 5
    assert negative["total"] == 2
    assert {item["original_text"] for item in negative["items"]} == {EXAM_STRESS, SAD}