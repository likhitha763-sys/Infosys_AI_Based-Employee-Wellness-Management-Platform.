"""Admin statistics for MoodMentor.

Counts only. Nothing here returns journal text, and nothing links an emotion
or a sentiment to a named user.
"""

from datetime import timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from .models import Analysis, AuditLog, RecommendationFeedback, User, utc_now


def _counts(db: Session, column):
    """{value: number of rows} for one column. An empty value is shown as 'unknown'."""
    rows = db.query(column, func.count()).group_by(column).all()
    return {str(key) if key is not None else "unknown": count for key, count in rows}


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