"""Check the monthly screen-time analytics against hand-calculated numbers.

The sample rows below exist only inside a throwaway in-memory database, so the
results can be checked exactly. Run from the project root:
    python backend/tests/check_screen_time_analytics.py
"""

import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app import models, screen_time
from backend.app.database import Base

failures = []

# 30 November 2026 (a Monday), 11:30 in India.
NOW = datetime(2026, 11, 30, 6, 0, 0, tzinfo=timezone.utc)


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


def add_day(db, user, day, seconds):
    db.add(models.DailyUsage(user_id=user.id, usage_date=day, total_seconds=seconds))


def add_activity(db, user, day, activity, seconds):
    db.add(models.ActivityUsage(user_id=user.id, usage_date=day, activity=activity, seconds=seconds))


def main():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        alice = models.User(full_name="Alice", email="a@example.com", password_hash="x")
        bob = models.User(full_name="Bob", email="b@example.com", password_hash="x")
        db.add_all([alice, bob])
        db.commit()
        screen_time.set_consent(db, alice, True, now=NOW)

        # November 2026 (Alice): 30m, 1h, 2h, 10m, 20m = 4h 0m over 5 days.
        add_day(db, alice, date(2026, 11, 2), 1800)
        add_day(db, alice, date(2026, 11, 3), 3600)
        add_day(db, alice, date(2026, 11, 9), 7200)
        add_day(db, alice, date(2026, 11, 10), 600)
        add_day(db, alice, date(2026, 11, 30), 1200)
        add_activity(db, alice, date(2026, 11, 2), "journal", 1200)
        add_activity(db, alice, date(2026, 11, 2), "recommendations", 600)
        add_activity(db, alice, date(2026, 11, 3), "journal", 3000)
        add_activity(db, alice, date(2026, 11, 3), "recommendations", 600)
        # October 2026 (Alice): two days of 4000 seconds.
        add_day(db, alice, date(2026, 10, 5), 4000)
        add_day(db, alice, date(2026, 10, 6), 4000)
        db.commit()

        nov = screen_time.get_month(db, alice, now=NOW)

        # --- Month totals ---
        check("defaults to the current month", (nov["year"], nov["month"]) == (2026, 11))
        check("November has 30 days", nov["days_in_month"] == 30)
        check("one entry per day up to today", len(nov["days"]) == 30)
        check("total is 14400 seconds", nov["total_seconds"] == 14400)
        check("total shows as 4 h 0 min", (nov["total_hours"], nov["total_minutes"]) == (4, 0))
        check("5 days have recorded usage", nov["days_with_data"] == 5)
        check("average over days with usage is 2880 s", nov["average_seconds_per_active_day"] == 2880)
        check("average shows as 0 h 48 min", (nov["average_hours"], nov["average_minutes"]) == (0, 48))
        check("a day without a record counts as 0", nov["days"][0] == {"date": "2026-11-01", "seconds": 0})

        # --- Most and least active day ---
        check("most active day is 9 Nov", nov["most_active_day"] == {"date": "2026-11-09", "seconds": 7200})
        check("least active day is 10 Nov", nov["least_active_day"] == {"date": "2026-11-10", "seconds": 600})

        # --- Weeks (Monday to Sunday) ---
        weeks = nov["weeks"]
        check("6 weekly groups touch November", len(weeks) == 6)
        check("week of 2 Nov totals 5400", weeks[1] == {"week_start": "2026-11-02", "seconds": 5400, "days_with_data": 2})
        check("week of 9 Nov totals 7800", weeks[2]["seconds"] == 7800)
        check("an empty week totals 0", weeks[3]["seconds"] == 0)
        check("week of 30 Nov totals 1200", weeks[5]["seconds"] == 1200)

        # --- Activities ---
        check(
            "activity totals add up",
            nov["activities"] == {"journal": 4200, "recommendations": 1200},
        )

        # --- Comparison with the month before ---
        check("previous month is October", (nov["previous_month"]["year"], nov["previous_month"]["month"]) == (2026, 10))
        check("October total is 8000", nov["previous_month"]["total_seconds"] == 8000)
        check("average fell 28 percent (2880 vs 4000)", nov["average_change_percent"] == -28)
        check("the drop is reported as an insight", nov["insights"] == [{"code": "usage_down", "params": {"percent": 28}}])

        # --- Previous months and navigation ---
        check(
            "available months list November and October",
            nov["available_months"] == [{"year": 2026, "month": 11}, {"year": 2026, "month": 10}],
        )
        octo = screen_time.get_month(db, alice, 2026, 10, now=NOW)
        check("October shows all 31 days", len(octo["days"]) == 31)
        check("October total is 8000", octo["total_seconds"] == 8000)
        check("October has no earlier month to compare", octo["previous_month"] is None)
        check("no comparison means no change figure", octo["average_change_percent"] is None)
        check("two days of data gives a 'limited data' note", octo["insights"][0]["code"] == "limited_data")

        # --- Empty and future months ---
        december = screen_time.get_month(db, alice, 2026, 12, now=NOW)
        check("a future month has no days", december["days"] == [])
        check("a future month has no usage insight", december["insights"] == [{"code": "no_data"}])

        # --- Tracking off ---
        bobs = screen_time.get_month(db, bob, now=NOW)
        check("Bob sees none of Alice's time", bobs["total_seconds"] == 0)
        check("Bob is told tracking is off", bobs["insights"][0] == {"code": "tracking_off"})

        # --- Invalid requests ---
        for year, month in ((2026, 13), (2026, 0), (1999, 5)):
            try:
                screen_time.get_month(db, alice, year, month, now=NOW)
                rejected = False
            except screen_time.InvalidMonthError:
                rejected = True
            check(f"year {year} month {month} is rejected", rejected)

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()