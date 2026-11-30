"""Check daily screen-time tracking using a fake clock (no waiting needed).

Uses an in-memory database. Run from the project root:
    python backend/tests/check_screen_time.py
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app import models, screen_time
from backend.app.database import Base

failures = []

# 06:00 UTC is 11:30 in India, so it is the same calendar date in both.
T0 = datetime(2026, 11, 30, 6, 0, 0, tzinfo=timezone.utc)


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


def after(seconds, start=T0):
    return start + timedelta(seconds=seconds)


def sessions_of(db, user):
    return list(
        db.scalars(
            select(models.UsageSession)
            .where(models.UsageSession.user_id == user.id)
            .order_by(models.UsageSession.id)
        )
    )


def main():
    try:
        ZoneInfo("Asia/Kolkata")
        has_zone_data = True
    except Exception:
        has_zone_data = False
    check("time zone data is installed (pip install tzdata)", has_zone_data)

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        alice = models.User(full_name="Alice", email="a@example.com", password_hash="x")
        bob = models.User(full_name="Bob", email="b@example.com", password_hash="x")
        db.add_all([alice, bob])
        db.commit()

        # --- Consent comes first ---
        result = screen_time.record_heartbeat(db, alice, "journal", now=T0)
        check("without consent nothing is tracked", result == {"tracking": False})
        check("without consent nothing is stored", len(sessions_of(db, alice)) == 0)

        screen_time.set_consent(db, alice, True, now=T0)
        check("consent is saved", alice.screen_time_consent is True)
        check("the consent time is saved", alice.screen_time_consent_at is not None)

        # --- Counting active time ---
        screen_time.record_heartbeat(db, alice, "journal", now=T0)
        today = screen_time.get_today(db, alice, now=T0)
        check("the first heartbeat starts a session but adds no time", today["total_seconds"] == 0)

        screen_time.record_heartbeat(db, alice, "journal", now=after(30))
        screen_time.record_heartbeat(db, alice, "recommendations", now=after(90))
        today = screen_time.get_today(db, alice, now=after(90))
        check("total is 90 seconds", today["total_seconds"] == 90)
        check("90 seconds shows as 0 h 1 min", (today["hours"], today["minutes"]) == (0, 1))
        check("journal time is 30 seconds", today["activities"].get("journal") == 30)
        check("recommendations time is 60 seconds", today["activities"].get("recommendations") == 60)

        # --- Being away is not counted ---
        away = after(90 + 600)  # ten minutes later
        screen_time.record_heartbeat(db, alice, "dashboard", now=away)
        today = screen_time.get_today(db, alice, now=away)
        check("time away is not counted", today["total_seconds"] == 90)
        sessions = sessions_of(db, alice)
        check("a new session starts after being away", len(sessions) == 2)
        check(
            "the old session ended when the user was last seen",
            screen_time.as_utc(sessions[0].ended_at) == after(90),
        )
        check("the old session recorded 90 active seconds", sessions[0].active_seconds == 90)

        screen_time.record_heartbeat(db, alice, "dashboard", now=after(20, away))
        today = screen_time.get_today(db, alice, now=after(20, away))
        check("time counts again once the user is back", today["total_seconds"] == 110)
        check("dashboard time is 20 seconds", today["activities"].get("dashboard") == 20)

        # --- Opting out ---
        screen_time.set_consent(db, alice, False, now=after(25, away))
        check("opting out closes the open session", all(s.ended_at for s in sessions_of(db, alice)))
        result = screen_time.record_heartbeat(db, alice, "journal", now=after(40, away))
        check("after opting out nothing is tracked", result == {"tracking": False})
        today = screen_time.get_today(db, alice, now=after(40, away))
        check("opting out keeps the earlier records", today["total_seconds"] == 110)
        check("opted-out user shows tracking as off", today["enabled"] is False)

        # --- Privacy between users ---
        bobs_today = screen_time.get_today(db, bob, now=away)
        check("another user sees none of Alice's time", bobs_today["total_seconds"] == 0)

        # --- Unknown activity, and a new day ---
        screen_time.set_consent(db, bob, True, now=T0)
        screen_time.record_heartbeat(db, bob, "hacking", now=T0)
        screen_time.record_heartbeat(db, bob, "hacking", now=after(40))
        today = screen_time.get_today(db, bob, now=after(40))
        check("an unknown activity is stored as 'other'", today["activities"] == {"other": 40})

        next_day = T0 + timedelta(days=1)
        screen_time.record_heartbeat(db, bob, "journal", now=next_day)
        screen_time.record_heartbeat(db, bob, "journal", now=after(30, next_day))
        check(
            "a new day starts its own total",
            screen_time.get_today(db, bob, now=after(30, next_day))["total_seconds"] == 30,
        )
        check(
            "the earlier day keeps its total",
            screen_time.get_today(db, bob, now=after(40))["total_seconds"] == 40,
        )
        rows = db.scalars(select(models.DailyUsage).where(models.DailyUsage.user_id == bob.id)).all()
        check("there is one row per day", len(rows) == 2)

        # --- Deleting records ---
        screen_time.delete_usage(db, alice.id)
        check(
            "deleting removes the user's records",
            screen_time.get_today(db, alice, now=away)["total_seconds"] == 0
            and len(sessions_of(db, alice)) == 0,
        )
        check(
            "deleting does not touch other users",
            screen_time.get_today(db, bob, now=after(40))["total_seconds"] == 40,
        )

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()