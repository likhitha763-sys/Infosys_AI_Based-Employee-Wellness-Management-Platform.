"""Daily screen-time tracking for MoodMentor (database logic, no web code).

How it works: while a user who has opted in is active, the frontend sends a
"heartbeat". Each heartbeat adds the time since the previous one to today's
total. If the gap is longer than IDLE_TIMEOUT_SECONDS the user counts as away:
nothing is added for the gap and a new session starts.
"""

import logging
import os
from datetime import timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from .models import ActivityUsage, DailyUsage, UsageSession, utc_now

logger = logging.getLogger("moodmentor.screen_time")

IDLE_TIMEOUT_SECONDS = 120
DEFAULT_ACTIVITY = "other"
ALLOWED_ACTIVITIES = ("dashboard", "journal", "recommendations", "goals", DEFAULT_ACTIVITY)


def _timezone():
    """The time zone that decides where one day ends and the next begins."""
    name = os.getenv("APP_TIMEZONE", "Asia/Kolkata")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        logger.warning("Time zone %r not found (run: pip install tzdata). Using UTC.", name)
        return timezone.utc


def as_utc(moment):
    """SQLite gives back times without a time zone; they were stored as UTC."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def local_date(moment):
    """The calendar date of a moment in the app's time zone."""
    return as_utc(moment).astimezone(_timezone()).date()


# ---------------------------------------------------------------------------
# Consent
# ---------------------------------------------------------------------------


def _open_sessions(db, user_id):
    return list(
        db.scalars(
            select(UsageSession)
            .where(UsageSession.user_id == user_id, UsageSession.ended_at.is_(None))
            .order_by(UsageSession.id)
        )
    )


def set_consent(db, user, enabled, now=None):
    """Turn tracking on or off for a user. Turning it off ends any open session."""
    now = as_utc(now or utc_now())
    user.screen_time_consent = bool(enabled)
    if enabled:
        user.screen_time_consent_at = now
    else:
        user.screen_time_consent_at = None
        for session in _open_sessions(db, user.id):
            session.ended_at = as_utc(session.last_seen_at)
    db.commit()
    db.refresh(user)
    return user


# ---------------------------------------------------------------------------
# Recording time
# ---------------------------------------------------------------------------


def _add_seconds(db, user_id, day, activity, seconds):
    """Add seconds to the day's total and to the activity's total."""
    daily = db.scalar(
        select(DailyUsage).where(DailyUsage.user_id == user_id, DailyUsage.usage_date == day)
    )
    if daily is None:
        daily = DailyUsage(user_id=user_id, usage_date=day, total_seconds=0)
        db.add(daily)
        db.flush()
    daily.total_seconds = DailyUsage.total_seconds + seconds

    row = db.scalar(
        select(ActivityUsage).where(
            ActivityUsage.user_id == user_id,
            ActivityUsage.usage_date == day,
            ActivityUsage.activity == activity,
        )
    )
    if row is None:
        row = ActivityUsage(user_id=user_id, usage_date=day, activity=activity, seconds=0)
        db.add(row)
        db.flush()
    row.seconds = ActivityUsage.seconds + seconds


def _apply_heartbeat(db, user_id, activity, now):
    sessions = _open_sessions(db, user_id)
    current = sessions[-1] if sessions else None
    for old in sessions[:-1]:  # only the newest session may stay open
        old.ended_at = as_utc(old.last_seen_at)

    credit = 0
    if current is not None:
        last_seen = as_utc(current.last_seen_at)
        gap = (now - last_seen).total_seconds()
        if gap > IDLE_TIMEOUT_SECONDS:
            current.ended_at = last_seen  # the user left when last seen
            current = None
        else:
            credit = max(0, int(gap))

    if current is None:
        db.add(UsageSession(user_id=user_id, started_at=now, last_seen_at=now, active_seconds=0))
    else:
        current.last_seen_at = now
        current.active_seconds += credit

    if credit > 0:
        _add_seconds(db, user_id, local_date(now), activity, credit)


def record_heartbeat(db, user, activity=DEFAULT_ACTIVITY, now=None):
    """Count the time since the user's last heartbeat. Ignored without consent."""
    if not user.screen_time_consent:
        return {"tracking": False}

    now = as_utc(now or utc_now())
    if activity not in ALLOWED_ACTIVITIES:
        activity = DEFAULT_ACTIVITY

    for attempt in (1, 2):
        try:
            _apply_heartbeat(db, user.id, activity, now)
            db.commit()
            break
        except IntegrityError:
            # Two heartbeats created the same day's row at once. Try once more.
            db.rollback()
            if attempt == 2:
                raise
    return {"tracking": True, "today_seconds": get_today(db, user, now)["total_seconds"]}


# ---------------------------------------------------------------------------
# Reading time
# ---------------------------------------------------------------------------


def get_today(db, user, now=None):
    """Today's total, in hours and minutes, with seconds per activity."""
    day = local_date(now or utc_now())
    daily = db.scalar(
        select(DailyUsage).where(DailyUsage.user_id == user.id, DailyUsage.usage_date == day)
    )
    total = daily.total_seconds if daily else 0
    rows = db.execute(
        select(ActivityUsage.activity, ActivityUsage.seconds).where(
            ActivityUsage.user_id == user.id, ActivityUsage.usage_date == day
        )
    ).all()
    return {
        "date": day.isoformat(),
        "enabled": bool(user.screen_time_consent),
        "total_seconds": total,
        "hours": total // 3600,
        "minutes": (total % 3600) // 60,
        "activities": {activity: seconds for activity, seconds in rows},
    }


# ---------------------------------------------------------------------------
# Privacy
# ---------------------------------------------------------------------------


def delete_usage(db, user_id):
    """Permanently delete all of one user's screen-time records."""
    counts = {}
    for name, model in (
        ("sessions", UsageSession),
        ("daily", DailyUsage),
        ("activities", ActivityUsage),
    ):
        counts[name] = db.execute(delete(model).where(model.user_id == user_id)).rowcount
    db.commit()
    return counts