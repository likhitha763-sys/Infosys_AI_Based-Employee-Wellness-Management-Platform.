"""A user's choices about suggested tips: saving, reading, statistics (database logic).

This module contains no web code. FastAPI (main.py) calls these functions.
Every query is limited to the logged-in user's own rows.
"""

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import Analysis, RecommendationFeedback, utc_now
from .recommendations import TIPS

DECISIONS = ("accepted", "rejected")
TIP_CATEGORY = {tip_id: category for category, tip_ids in TIPS.items() for tip_id in tip_ids}


class UnknownTipError(ValueError):
    """The tip id is not one of MoodMentor's suggestions."""


class InvalidDecisionError(ValueError):
    """The decision is not 'accepted' or 'rejected'."""


class AnalysisNotFoundError(LookupError):
    """The entry does not exist, or belongs to someone else."""


def save_feedback(db: Session, user, analysis_id, tip_id, decision, language=None):
    """Record (or change) the user's choice about one tip on one of their entries."""
    if decision not in DECISIONS:
        raise InvalidDecisionError("Decision must be accepted or rejected.")
    category = TIP_CATEGORY.get(tip_id)
    if category is None:
        raise UnknownTipError("Unknown suggestion.")
    owned = db.scalar(
        select(Analysis.id).where(Analysis.id == analysis_id, Analysis.user_id == user.id)
    )
    if owned is None:
        raise AnalysisNotFoundError("Entry not found.")

    for attempt in (1, 2):
        try:
            row = db.scalar(
                select(RecommendationFeedback).where(
                    RecommendationFeedback.user_id == user.id,
                    RecommendationFeedback.analysis_id == analysis_id,
                    RecommendationFeedback.tip_id == tip_id,
                )
            )
            if row is None:
                row = RecommendationFeedback(
                    user_id=user.id, analysis_id=analysis_id, tip_id=tip_id,
                    category=category, decision=decision, language=language,
                )
                db.add(row)
            else:
                row.decision = decision
                row.language = language
                row.updated_at = utc_now()
            db.commit()
            db.refresh(row)
            return row
        except IntegrityError:
            # Two clicks arrived at the same moment. Try once more.
            db.rollback()
            if attempt == 2:
                raise


def get_choices(db: Session, user_id, analysis_id):
    """{tip_id: decision} for one entry. Empty if the entry is not the user's."""
    rows = db.execute(
        select(RecommendationFeedback.tip_id, RecommendationFeedback.decision).where(
            RecommendationFeedback.user_id == user_id,
            RecommendationFeedback.analysis_id == analysis_id,
        )
    ).all()
    return {tip_id: decision for tip_id, decision in rows}


def get_stats(db: Session, user_id):
    """Accepted and rejected counts, overall and per category."""
    rows = db.execute(
        select(
            RecommendationFeedback.category,
            RecommendationFeedback.decision,
            func.count(),
        )
        .where(RecommendationFeedback.user_id == user_id)
        .group_by(RecommendationFeedback.category, RecommendationFeedback.decision)
    ).all()

    by_category = {}
    for category, decision, count in rows:
        entry = by_category.setdefault(category, {"category": category, "accepted": 0, "rejected": 0})
        entry[decision] = count

    accepted = sum(item["accepted"] for item in by_category.values())
    rejected = sum(item["rejected"] for item in by_category.values())
    total = accepted + rejected
    categories = sorted(
        by_category.values(),
        key=lambda item: (-(item["accepted"] + item["rejected"]), item["category"]),
    )
    return {
        "accepted": accepted,
        "rejected": rejected,
        "total": total,
        "accepted_percent": round(100 * accepted / total) if total else None,
        "categories": categories,
    }


def delete_feedback(db: Session, user_id):
    """Delete all of one user's suggestion choices. Returns how many were deleted."""
    result = db.execute(
        delete(RecommendationFeedback).where(RecommendationFeedback.user_id == user_id)
    )
    db.commit()
    return result.rowcount