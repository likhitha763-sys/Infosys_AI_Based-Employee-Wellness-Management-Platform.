"""Check accept/reject choices on suggestions: saving, statistics, privacy.

Uses an in-memory database. Run from the project root:
    python backend/tests/check_rec_feedback.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from backend.app import models, rec_feedback as rf
from backend.app.analyses import delete_all_analyses, save_analyses
from backend.app.database import Base
from backend.app.recommendations import TIPS

failures = []


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


def entry(text):
    return {
        "original_text": text, "processed_text": text, "positive_score": 0.0,
        "negative_score": 0.5, "neutral_score": 0.5, "compound_score": -0.5,
        "sentiment": "Negative",
    }


def raises(error_type, function, *arguments):
    try:
        function(*arguments)
    except error_type:
        return True
    except Exception:
        return False
    return False


def count_rows(db, user_id):
    return db.scalar(
        select(func.count()).select_from(models.RecommendationFeedback)
        .where(models.RecommendationFeedback.user_id == user_id)
    )


def main():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        alice = models.User(full_name="Alice", email="a@example.com", password_hash="x")
        bob = models.User(full_name="Bob", email="b@example.com", password_hash="x")
        db.add_all([alice, bob])
        db.commit()
        a1, a2 = (record.id for record in save_analyses(db, alice.id, [entry("one"), entry("two")]))
        [b1] = [record.id for record in save_analyses(db, bob.id, [entry("bob")])]

        # --- The tip list ---
        check(
            "every tip id has a category",
            all(tip in rf.TIP_CATEGORY for ids in TIPS.values() for tip in ids),
        )
        check("a tip maps to its own category", rf.TIP_CATEGORY["rec_anger_2"] == "anger")

        # --- Saving a choice ---
        row = rf.save_feedback(db, alice, a1, "rec_sadness_1", "accepted", "te")
        check("a choice is saved", row.decision == "accepted" and row.category == "sadness")
        check("the language is saved with it", row.language == "te")
        rf.save_feedback(db, alice, a1, "rec_sadness_1", "rejected", "te")
        check("choosing again changes the choice", count_rows(db, alice.id) == 1)
        check("the new choice replaces the old one", rf.get_choices(db, alice.id, a1) == {"rec_sadness_1": "rejected"})

        # --- Checking what is accepted ---
        check("an unknown tip is refused", raises(rf.UnknownTipError, rf.save_feedback, db, alice, a1, "rec_made_up", "accepted"))
        check("an unknown decision is refused", raises(rf.InvalidDecisionError, rf.save_feedback, db, alice, a1, "rec_sadness_1", "maybe"))
        check("someone else's entry is refused", raises(rf.AnalysisNotFoundError, rf.save_feedback, db, bob, a1, "rec_sadness_1", "accepted"))
        check("an entry that does not exist is refused", raises(rf.AnalysisNotFoundError, rf.save_feedback, db, alice, 9999, "rec_sadness_1", "accepted"))
        check("a refused choice saves nothing", count_rows(db, alice.id) == 1 and count_rows(db, bob.id) == 0)

        # --- Reading choices ---
        check("another user sees no choices on Alice's entry", rf.get_choices(db, bob.id, a1) == {})
        check("an entry without choices gives an empty result", rf.get_choices(db, alice.id, a2) == {})

        # --- Statistics ---
        rf.save_feedback(db, alice, a1, "rec_sadness_2", "rejected")
        rf.save_feedback(db, alice, a1, "rec_anger_1", "accepted")
        rf.save_feedback(db, alice, a2, "rec_sadness_1", "accepted")
        stats = rf.get_stats(db, alice.id)
        check("accepted count", stats["accepted"] == 2)
        check("rejected count", stats["rejected"] == 2)
        check("total", stats["total"] == 4)
        check("accepted share is rounded", stats["accepted_percent"] == 50)
        check(
            "categories are listed busiest first",
            stats["categories"] == [
                {"category": "sadness", "accepted": 1, "rejected": 2},
                {"category": "anger", "accepted": 1, "rejected": 0},
            ],
        )
        empty = rf.get_stats(db, bob.id)
        check("a user with no choices has empty statistics", empty["total"] == 0 and empty["accepted_percent"] is None and empty["categories"] == [])
        rf.save_feedback(db, alice, a1, "rec_sadness_1", "accepted")
        rf.save_feedback(db, alice, a1, "rec_sadness_2", "accepted")
        check("changing a choice changes the statistics", rf.get_stats(db, alice.id)["accepted_percent"] == 100)

        # --- Privacy ---
        rf.save_feedback(db, bob, b1, "rec_fear_1", "accepted")
        deleted = delete_all_analyses(db, alice.id)
        check("deleting analyses still returns how many were deleted", deleted == 2)
        check("deleting analyses also deletes the choices on them", count_rows(db, alice.id) == 0)
        check("another user's choices are untouched", count_rows(db, bob.id) == 1)

        db.delete(bob)
        db.commit()
        check(
            "deleting a user deletes their choices",
            db.scalar(select(func.count()).select_from(models.RecommendationFeedback)) == 0,
        )

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()