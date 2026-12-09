"""Pytest tests for the admin statistics route.

Run from the project folder:
    python -m pytest backend/tests/test_admin.py -v

Every test gets its own empty in-memory database, so the real moodmentor.db
is never touched and the counts below are exact.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app import models
from backend.app.database import Base, get_db
from backend.app.main import app

PASSWORD = "GoodPass123"
PRIVATE_NOTE = "PRIVATE_MARKER_8431 I felt very sad about my exam"


@pytest.fixture
def session_factory(monkeypatch):
    """A fresh in-memory database for one test."""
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


def login_headers(client, email):
    """Register an account, log in, and return the Authorization header."""
    body = {"full_name": "Test", "email": email, "password": PASSWORD}
    client.post("/api/auth/register", json=body)
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def make_admin(session_factory, email):
    """Set the admin flag directly in the test database (never through the API)."""
    db = session_factory()
    user = db.query(models.User).filter(models.User.email == email).first()
    user.is_admin = True
    db.commit()
    db.close()


def admin_headers(client, session_factory, email="admin@example.com"):
    headers = login_headers(client, email)
    make_admin(session_factory, email)
    return headers


# --- access control (negative cases) ---------------------------------------


def test_stats_needs_login(client):
    assert client.get("/api/admin/stats").status_code == 401


def test_normal_user_is_refused(client):
    headers = login_headers(client, "user@example.com")
    assert client.get("/api/admin/stats", headers=headers).status_code == 403


def test_registering_cannot_create_admin(client):
    body = {
        "full_name": "Sneaky",
        "email": "sneaky@example.com",
        "password": PASSWORD,
        "is_admin": True,
    }
    response = client.post("/api/auth/register", json=body)
    if response.status_code == 201:  # extra field ignored: the account is a normal user
        login = client.post(
            "/api/auth/login", json={"email": "sneaky@example.com", "password": PASSWORD}
        )
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        assert client.get("/api/admin/stats", headers=headers).status_code == 403
    else:  # or the extra field is rejected outright
        assert response.status_code == 422


# --- what an admin gets (positive cases) -----------------------------------


def test_admin_gets_stats(client, session_factory):
    headers = admin_headers(client, session_factory)
    response = client.get("/api/admin/stats", headers=headers)
    assert response.status_code == 200
    stats = response.json()
    assert {"generated_at", "users", "analyses", "suggestions"} <= set(stats)
    assert stats["users"]["total"] == 1
    assert stats["users"]["admins"] == 1


def test_stats_counts_are_correct(client, session_factory):
    admin = admin_headers(client, session_factory)
    user = login_headers(client, "user@example.com")
    client.post("/api/analyze", json={"text": "I am very happy today. Everything is going well!"}, headers=user)
    client.post("/api/analyze", json={"text": "I feel very sad and disappointed today."}, headers=user)

    stats = client.get("/api/admin/stats", headers=admin).json()

    assert stats["users"]["total"] == 2
    assert stats["users"]["admins"] == 1
    assert stats["users"]["by_language"] == {"en": 2}
    assert stats["analyses"]["total"] == 2
    assert stats["analyses"]["by_sentiment"] == {"Positive": 1, "Negative": 1}


# --- privacy and audit ------------------------------------------------------


def test_stats_never_contain_journal_text(client, session_factory):
    admin = admin_headers(client, session_factory)
    user = login_headers(client, "user@example.com")
    client.post("/api/analyze", json={"text": PRIVATE_NOTE}, headers=user)

    response = client.get("/api/admin/stats", headers=admin)

    assert response.status_code == 200
    assert "PRIVATE_MARKER_8431" not in response.text
    assert "user@example.com" not in response.text


def test_admin_view_is_audited(client, session_factory):
    admin = admin_headers(client, session_factory)
    client.get("/api/admin/stats", headers=admin)

    db = session_factory()
    rows = db.query(models.AuditLog).all()
    actions = [row.action for row in rows]
    db.close()

    assert actions == ["view_stats"]


def test_refused_request_is_not_audited(client, session_factory):
    user = login_headers(client, "user@example.com")
    client.get("/api/admin/stats", headers=user)

    db = session_factory()
    count = db.query(models.AuditLog).count()
    db.close()

    assert count == 0
    
def test_me_reports_the_admin_flag(client, session_factory):
    admin = admin_headers(client, session_factory)
    user = login_headers(client, "user@example.com")
    assert client.get("/api/auth/me", headers=admin).json()["is_admin"] is True
    assert client.get("/api/auth/me", headers=user).json()["is_admin"] is False