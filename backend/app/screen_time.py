"""Daily screen-time tracking for MoodMentor (database logic, no web code).

How it works: while a user who has opted in is active, the frontend sends a
"heartbeat". Each heartbeat adds the time since the previous one to today's
total. If the gap is longer than IDLE_TIMEOUT_SECONDS the user counts as away:
nothing is added for the gap and a new session starts.
"""

import logging
import os
import calendar
from datetime import date, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import delete, func, select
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

# ---------------------------------------------------------------------------
# Monthly analytics
# ---------------------------------------------------------------------------

MIN_YEAR = 2020
MAX_YEAR = 2100
CHANGE_NOTICE_PERCENT = 20  # a change this big is mentioned in the insights
LONG_AVERAGE_SECONDS = 2 * 3600  # an average this long adds a gentle balance reminder


class InvalidMonthError(ValueError):
    """Raised when the requested year or month is out of range."""


def _hours_minutes(seconds):
    return seconds // 3600, (seconds % 3600) // 60


def _month_bounds(year, month):
    """First and last calendar date of a month."""
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def _previous_month(year, month):
    return (year - 1, 12) if month == 1 else (year, month - 1)


def _daily_totals(db, user_id, first, last):
    """{date: seconds} for the days that have a record between first and last."""
    rows = db.execute(
        select(DailyUsage.usage_date, DailyUsage.total_seconds).where(
            DailyUsage.user_id == user_id,
            DailyUsage.usage_date >= first,
            DailyUsage.usage_date <= last,
        )
    ).all()
    return {day: seconds for day, seconds in rows}


def _previous_summary(db, user_id, year, month):
    """Totals of the month before, or None if there is no recorded usage in it."""
    prev_year, prev_month = _previous_month(year, month)
    if prev_year < MIN_YEAR:
        return None
    first, last = _month_bounds(prev_year, prev_month)
    used = [s for s in _daily_totals(db, user_id, first, last).values() if s > 0]
    if not used:
        return None
    total = sum(used)
    return {
        "year": prev_year,
        "month": prev_month,
        "total_seconds": total,
        "average_seconds_per_active_day": total // len(used),
        "days_with_data": len(used),
    }


def _insights(enabled, days_with_data, average, change):
    """Simple, supportive observations as codes (the frontend writes the sentences)."""
    insights = []
    if not enabled:
        insights.append({"code": "tracking_off"})
    if days_with_data == 0:
        insights.append({"code": "no_data"})
        return insights
    if days_with_data < 3:
        insights.append({"code": "limited_data", "params": {"days": days_with_data}})
    if average >= LONG_AVERAGE_SECONDS:
        insights.append({"code": "long_average"})
    if change is not None:
        if change >= CHANGE_NOTICE_PERCENT:
            insights.append({"code": "usage_up", "params": {"percent": change}})
        elif change <= -CHANGE_NOTICE_PERCENT:
            insights.append({"code": "usage_down", "params": {"percent": abs(change)}})
        else:
            insights.append({"code": "usage_steady"})
    return insights


def get_month(db, user, year=None, month=None, now=None):
    """Screen-time analytics for one month (the current month if none is given)."""
    today = local_date(now or utc_now())
    year = today.year if year is None else year
    month = today.month if month is None else month
    if not (MIN_YEAR <= year <= MAX_YEAR) or not (1 <= month <= 12):
        raise InvalidMonthError("Please choose a valid month.")

    first, last = _month_bounds(year, month)
    totals = _daily_totals(db, user.id, first, last)

    # One entry per day up to today (a day with no record is 0). Future days are left out.
    days = []
    day = first
    while day <= min(last, today):
        days.append({"date": day.isoformat(), "seconds": totals.get(day, 0)})
        day += timedelta(days=1)

    used = [item for item in days if item["seconds"] > 0]
    total = sum(item["seconds"] for item in days)
    average = total // len(used) if used else 0
    most_active = max(used, key=lambda item: item["seconds"]) if used else None
    least_active = min(used, key=lambda item: item["seconds"]) if len(used) >= 2 else None

    weeks = {}
    for item in days:
        item_date = date.fromisoformat(item["date"])
        start = item_date - timedelta(days=item_date.weekday())  # Monday
        week = weeks.setdefault(
            start, {"week_start": start.isoformat(), "seconds": 0, "days_with_data": 0}
        )
        week["seconds"] += item["seconds"]
        if item["seconds"] > 0:
            week["days_with_data"] += 1

    activity_rows = db.execute(
        select(ActivityUsage.activity, func.sum(ActivityUsage.seconds))
        .where(
            ActivityUsage.user_id == user.id,
            ActivityUsage.usage_date >= first,
            ActivityUsage.usage_date <= last,
        )
        .group_by(ActivityUsage.activity)
    ).all()

    previous = _previous_summary(db, user.id, year, month)
    change = None
    if previous and average > 0:
        previous_average = previous["average_seconds_per_active_day"]
        change = round(100 * (average - previous_average) / previous_average)

    recorded_dates = db.scalars(
        select(DailyUsage.usage_date).where(
            DailyUsage.user_id == user.id, DailyUsage.total_seconds > 0
        )
    ).all()
    months = {(d.year, d.month) for d in recorded_dates}
    months.add((today.year, today.month))  # the current month can always be opened

    total_hours, total_minutes = _hours_minutes(total)
    average_hours, average_minutes = _hours_minutes(average)
    return {
        "year": year,
        "month": month,
        "days_in_month": last.day,
        "enabled": bool(user.screen_time_consent),
        "total_seconds": total,
        "total_hours": total_hours,
        "total_minutes": total_minutes,
        "days_with_data": len(used),
        "average_seconds_per_active_day": average,
        "average_hours": average_hours,
        "average_minutes": average_minutes,
        "most_active_day": most_active,
        "least_active_day": least_active,
        "days": days,
        "weeks": list(weeks.values()),
        "activities": {name: int(seconds) for name, seconds in activity_rows},
        "previous_month": previous,
        "average_change_percent": change,
        "insights": _insights(bool(user.screen_time_consent), len(used), average, change),
        "available_months": [
            {"year": y, "month": m} for y, m in sorted(months, reverse=True)
        ],
    }