"""Check the Milestone 3 database changes: language, consent, screen-time tables.

Uses a throwaway SQLite file, so your real moodmentor.db is never touched.
Run from the project root:
    python backend/tests/check_screen_time_schema.py
"""

import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app import models
from backend.app.database import Base, add_missing_columns

failures = []


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


def run_checks(engine):
    # An OLD users table (as before Milestone 3) with one existing user.
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, full_name VARCHAR(100), "
            "email VARCHAR(255), password_hash VARCHAR(255), created_at DATETIME)"
        ))
        connection.execute(text(
            "INSERT INTO users (full_name, email, password_hash) "
            "VALUES ('Old User', 'old@example.com', 'x')"
        ))

    Base.metadata.create_all(bind=engine)
    added = add_missing_columns(engine)

    check("users gets preferred_language", "preferred_language" in added)
    check("users gets screen_time_consent", "screen_time_consent" in added)
    check("users gets screen_time_consent_at", "screen_time_consent_at" in added)

    tables = set(inspect(engine).get_table_names())
    for name in ("usage_sessions", "daily_usage", "activity_usage"):
        check(f"table {name} exists", name in tables)

    with engine.connect() as connection:
        row = connection.execute(text(
            "SELECT preferred_language, screen_time_consent FROM users WHERE id = 1"
        )).one()
    check("existing user defaults to English", row[0] == "en")
    check("existing user has tracking OFF (no consent)", not row[1])

    check("running the upgrade twice adds nothing", add_missing_columns(engine) == [])

    with Session(engine) as db:
        db.add(models.DailyUsage(user_id=1, usage_date=date(2026, 11, 29), total_seconds=60))
        db.commit()
        db.add(models.DailyUsage(user_id=1, usage_date=date(2026, 11, 29), total_seconds=30))
        try:
            db.commit()
            blocked = False
        except IntegrityError:
            db.rollback()
            blocked = True
    check("only one daily row per user per day", blocked)


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        engine = create_engine(f"sqlite:///{Path(folder) / 'test.db'}")
        try:
            run_checks(engine)
        finally:
            engine.dispose()

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()