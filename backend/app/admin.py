"""Admin statistics for MoodMentor.

Counts only. Nothing here returns journal text, and nothing links an emotion
or a sentiment to a named user.
"""

from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .models import Analysis, AuditLog, RecommendationFeedback, User, utc_now


def _counts(db: Session, column):
    """{value: number of rows} for one column. An empty value is shown as 'unknown'."""
    rows = db.query(column, func.count()).group_by(column).all()
    return {str(key) if key is not None else "unknown": count for key, count in rows}

def _users_with_entries(db: Session, days: int | None = None):
    """Number of different users who saved an entry (in the last `days` days, if given)."""
    query = db.query(func.count(func.distinct(Analysis.user_id)))
    if days is not None:
        query = query.filter(Analysis.created_at >= utc_now() - timedelta(days=days))
    return query.scalar() or 0

def build_admin_stats(db: Session):
    """Aggregate numbers about the whole app."""
    total_users = db.query(func.count(User.id)).scalar() or 0
    admins = db.query(func.count(User.id)).filter(User.is_admin.is_(True)).scalar() or 0
    with_consent = (
        db.query(func.count(User.id)).filter(User.screen_time_consent.is_(True)).scalar() or 0
    )
    new_this_week = (
        db.query(func.count(User.id))
        .filter(User.created_at >= utc_now() - timedelta(days=7))
        .scalar()
        or 0
    )
    feedback = _counts(db, RecommendationFeedback.decision)

    return {
        "generated_at": utc_now().isoformat(),
        "users": {
            "total": total_users,
            "admins": admins,
            "new_last_7_days": new_this_week,
            "with_saved_entries": _users_with_entries(db),
            "active_last_7_days": _users_with_entries(db, 7),
            "active_last_30_days": _users_with_entries(db, 30),
            "screen_time_consent": with_consent,
            "screen_time_consent_percent": round(100 * with_consent / total_users)
            if total_users
            else 0,
            "by_language": _counts(db, User.preferred_language),
        },
        "analyses": {
            "total": db.query(func.count(Analysis.id)).scalar() or 0,
            "by_sentiment": _counts(db, Analysis.sentiment),
            "by_emotion": _counts(db, Analysis.predicted_emotion),
            "by_entry_language": _counts(db, Analysis.source_language),
        },
        "suggestions": {
            "accepted": feedback.get("accepted", 0),
            "rejected": feedback.get("rejected", 0),
        },
    }


def record_audit(db: Session, admin: User, action: str, detail: str | None = None):
    """Write one line to the audit log. Never put journal text in `detail`."""
    db.add(AuditLog(admin_id=admin.id, action=action, detail=detail))
    db.commit()
    
# --- how many people actually use the app ------------------------------------


def stats_for(client, headers):
    return client.get("/api/admin/stats", headers=headers).json()["users"]


def test_only_users_with_saved_entries_count_as_active(client, session_factory):
    admin = admin_headers(client, session_factory)
    user = login_headers(client, "user@example.com")
    login_headers(client, "idle@example.com")  # registered, never saves anything
    client.post("/api/analyze", json={"text": "I am very happy today. Everything is going well!"}, headers=user)

    users = stats_for(client, admin)

    assert users["total"] == 3
    assert users["with_saved_entries"] == 1
    assert users["active_last_7_days"] == 1
    assert users["active_last_30_days"] == 1


def test_entry_that_was_not_saved_does_not_count(client, session_factory):
    admin = admin_headers(client, session_factory)
    user = login_headers(client, "user@example.com")
    client.post("/api/analyze?save=false", json={"text": "I am very happy today."}, headers=user)

    users = stats_for(client, admin)

    assert users["with_saved_entries"] == 0
    assert users["active_last_7_days"] == 0


def test_old_entries_are_not_recent_activity(client, session_factory):
    admin = admin_headers(client, session_factory)
    user = login_headers(client, "user@example.com")
    client.post("/api/analyze", json={"text": "I am very happy today."}, headers=user)
    db = session_factory()
    entry = db.query(models.Analysis).first()
    entry.created_at = models.utc_now() - timedelta(days=40)
    db.commit()
    db.close()

    users = stats_for(client, admin)

    assert users["with_saved_entries"] == 1
    assert users["active_last_30_days"] == 0
    assert users["active_last_7_days"] == 0


def test_one_user_with_many_entries_counts_once(client, session_factory):
    admin = admin_headers(client, session_factory)
    user = login_headers(client, "user@example.com")
    for text in ["I am happy.", "I feel sad today.", "The meeting is at 10 AM."]:
        client.post("/api/analyze", json={"text": text}, headers=user)

    users = stats_for(client, admin)

    assert users["with_saved_entries"] == 1
    assert users["active_last_7_days"] == 1
    
def list_users(db: Session, limit: int = 20, offset: int = 0, query: str | None = None):
    """Account details for the admin Users table: no journal text, no password data.

    `query` searches names and emails. A typed % or _ is searched literally.
    """
    conditions = []
    if query and query.strip():
        text = query.strip()
        conditions.append(
            or_(
                User.full_name.icontains(text, autoescape=True),
                User.email.icontains(text, autoescape=True),
            )
        )

    # One row per user: how many entries they saved and when the latest one was.
    usage = (
        select(
            Analysis.user_id.label("user_id"),
            func.count(Analysis.id).label("entry_count"),
            func.max(Analysis.created_at).label("last_entry_at"),
        )
        .group_by(Analysis.user_id)
        .subquery()
    )

    total = db.scalar(select(func.count()).select_from(User).where(*conditions))
    rows = db.execute(
        select(User, usage.c.entry_count, usage.c.last_entry_at)
        .outerjoin(usage, usage.c.user_id == User.id)
        .where(*conditions)
        .order_by(User.created_at.desc(), User.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    items = [
        {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "role": "Admin" if user.is_admin else "User",
            "joined": user.created_at.isoformat() if user.created_at else None,
            "entries": entry_count or 0,
            "last_entry_at": last_entry_at.isoformat() if last_entry_at else None,
        }
        for user, entry_count, last_entry_at in rows
    ]
    return {"total": total or 0, "items": items}