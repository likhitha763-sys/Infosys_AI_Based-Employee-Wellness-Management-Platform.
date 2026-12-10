"""Saving and reading analysis results (database logic).

This module contains no web code. FastAPI (main.py) calls these functions.
"""

from datetime import datetime, time, timezone
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .models import Analysis, RecommendationFeedback

# Fields every result has.
REQUIRED_FIELDS = (
    "original_text",
    "processed_text",
    "positive_score",
    "negative_score",
    "neutral_score",
    "compound_score",
    "sentiment",
)

# Fields that may be missing (emotion detection is optional).
OPTIONAL_FIELDS = ("predicted_emotion", "emotion_confidence", "source_language", "translated_text")

def _conditions(user_id, query=None, sentiment=None, emotion=None, date_from=None, date_to=None):
    """The WHERE conditions for a user's history.

    The user_id condition is always first and always present, so a filter can only
    narrow the user's own entries, never reach someone else's.
    """
    conditions = [Analysis.user_id == user_id]
    if query and query.strip():
        # autoescape: a typed % or _ is searched for literally, not used as a wildcard
        conditions.append(Analysis.original_text.icontains(query.strip(), autoescape=True))
    if sentiment:
        conditions.append(Analysis.sentiment == sentiment)
    if emotion:
        conditions.append(Analysis.predicted_emotion == emotion)
    if date_from:
        conditions.append(
            Analysis.created_at >= datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        )
    if date_to:
        conditions.append(
            Analysis.created_at <= datetime.combine(date_to, time.max, tzinfo=timezone.utc)
        )
    return conditions


def list_analyses(db: Session, user_id, limit=20, offset=0, **filters):
    """Return a page of a user's saved analyses, newest first.

    Optional filters: query, sentiment, emotion, date_from, date_to.
    """
    query = (
        select(Analysis)
        .where(*_conditions(user_id, **filters))
        .order_by(Analysis.created_at.desc(), Analysis.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(query))


def count_analyses(db: Session, user_id, **filters):
    """Return how many analyses a user has saved (that match the filters, if given)."""
    query = select(func.count()).select_from(Analysis).where(*_conditions(user_id, **filters))
    return db.scalar(query)


def list_all_analyses(db: Session, user_id, **filters):
    """Return every saved analysis of a user, newest first (for the data export)."""
    query = (
        select(Analysis)
        .where(*_conditions(user_id, **filters))
        .order_by(Analysis.created_at.desc(), Analysis.id.desc())
    )
    return list(db.scalars(query))

def save_analyses(db: Session, user_id, results):
    """Save several analysis results for a user in one transaction."""
    records = []
    for result in results:
        values = {field: result[field] for field in REQUIRED_FIELDS}
        values.update({field: result.get(field) for field in OPTIONAL_FIELDS})
        records.append(Analysis(user_id=user_id, **values))
    db.add_all(records)
    db.commit()
    return records

def delete_all_analyses(db: Session, user_id):
    """Delete every saved analysis of a user, and the suggestion choices made on them."""
    db.execute(delete(RecommendationFeedback).where(RecommendationFeedback.user_id == user_id))
    result = db.execute(delete(Analysis).where(Analysis.user_id == user_id))
    db.commit()
    return result.rowcount