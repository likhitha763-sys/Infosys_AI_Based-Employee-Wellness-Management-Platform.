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
    
    
# --- the admin Users table ----------------------------------------------------


def users_data(client, headers, **params):
    response = client.get("/api/admin/users", params=params, headers=headers)
    assert response.status_code == 200
    return response.json()


def user_emails(client, headers, **params):
    return {item["email"] for item in users_data(client, headers, **params)["items"]}


def test_user_list_needs_login(client):
    assert client.get("/api/admin/users").status_code == 401


def test_normal_user_cannot_list_users(client):
    headers = login_headers(client, "user@example.com")
    assert client.get("/api/admin/users", headers=headers).status_code == 403


def test_admin_sees_account_details_only(client, session_factory):
    admin = admin_headers(client, session_factory)
    login_headers(client, "user@example.com")

    data = users_data(client, admin)

    by_email = {item["email"]: item for item in data["items"]}
    assert data["total"] == 2
    assert set(by_email) == {"admin@example.com", "user@example.com"}
    assert by_email["admin@example.com"]["role"] == "Admin"
    assert by_email["user@example.com"]["role"] == "User"
    assert set(by_email["user@example.com"]) == {
        "id", "full_name", "email", "role", "joined", "entries", "last_entry_at",
    }


def test_entry_count_and_last_entry_per_user(client, session_factory):
    admin = admin_headers(client, session_factory)
    user = login_headers(client, "user@example.com")
    login_headers(client, "idle@example.com")  # never saves anything
    for text in ["I am very happy today.", "I feel sad today."]:
        client.post("/api/analyze", json={"text": text}, headers=user)

    by_email = {item["email"]: item for item in users_data(client, admin)["items"]}

    assert by_email["user@example.com"]["entries"] == 2
    assert by_email["user@example.com"]["last_entry_at"] is not None
    assert by_email["idle@example.com"]["entries"] == 0
    assert by_email["idle@example.com"]["last_entry_at"] is None


def test_user_list_never_contains_journal_text_or_password_data(client, session_factory):
    admin = admin_headers(client, session_factory)
    user = login_headers(client, "user@example.com")
    client.post("/api/analyze", json={"text": PRIVATE_NOTE}, headers=user)

    response = client.get("/api/admin/users", headers=admin)

    assert response.status_code == 200
    assert "PRIVATE_MARKER_8431" not in response.text
    assert "argon2" not in response.text
    assert "password" not in response.text


def test_search_by_email_is_case_insensitive(client, session_factory):
    admin = admin_headers(client, session_factory)
    login_headers(client, "user@example.com")
    login_headers(client, "idle@example.com")

    assert user_emails(client, admin, q="IDLE") == {"idle@example.com"}
    assert len(user_emails(client, admin, q="example")) == 3


@pytest.mark.parametrize("symbol", ["%", "_"])
def test_search_treats_wildcards_literally(client, session_factory, symbol):
    admin = admin_headers(client, session_factory)
    login_headers(client, "user@example.com")

    assert users_data(client, admin, q=symbol)["total"] == 0


def test_user_list_paging(client, session_factory):
    admin = admin_headers(client, session_factory)
    for name in ["a", "b", "c"]:
        login_headers(client, f"{name}@example.com")

    first = users_data(client, admin, limit=2)
    second = users_data(client, admin, limit=2, offset=2)
    past_end = users_data(client, admin, limit=2, offset=4)

    assert first["total"] == 4 and len(first["items"]) == 2
    assert len(second["items"]) == 2
    assert past_end["items"] == []
    ids = [item["id"] for item in first["items"] + second["items"]]
    assert len(set(ids)) == 4  # no user appears on two pages


@pytest.mark.parametrize("limit", [0, 101])
def test_user_list_limit_is_checked(client, session_factory, limit):
    admin = admin_headers(client, session_factory)
    response = client.get("/api/admin/users", params={"limit": limit}, headers=admin)
    assert response.status_code == 422


def test_viewing_users_is_audited_without_the_search_text(client, session_factory):
    admin = admin_headers(client, session_factory)
    client.get("/api/admin/users", params={"q": "idle"}, headers=admin)

    db = session_factory()
    rows = db.query(models.AuditLog).all()
    result = [(row.action, row.detail) for row in rows]
    db.close()

    assert result == [("view_users", None)]


def test_refused_user_list_is_not_audited(client, session_factory):
    user = login_headers(client, "user@example.com")
    client.get("/api/admin/users", headers=user)

    db = session_factory()
    count = db.query(models.AuditLog).count()
    db.close()

    assert count == 0