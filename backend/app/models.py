"""Database tables for MoodMentor."""

from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utc_now():
    """Current time in UTC."""
    return datetime.now(timezone.utc)


class User(Base):
    """A registered person."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

        # Milestone 3: language choice and screen-time consent
    preferred_language: Mapped[str] = mapped_column(
        String(5), default="en", server_default="en"
    )
    screen_time_consent: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )
    screen_time_consent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
        # Milestone 4: admin role. It is never set through the API.
    is_admin: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )
    
    analyses: Mapped[list["Analysis"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    goals: Mapped[list["Goal"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    feedback: Mapped[list["RecommendationFeedback"]] = relationship(
        cascade="all, delete-orphan"
    )


class Analysis(Base):
    """One saved sentiment result, owned by a user."""

    __tablename__ = "analyses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    original_text: Mapped[str] = mapped_column(Text)
    processed_text: Mapped[str] = mapped_column(Text)
    positive_score: Mapped[float] = mapped_column(Float)
    negative_score: Mapped[float] = mapped_column(Float)
    neutral_score: Mapped[float] = mapped_column(Float)
    compound_score: Mapped[float] = mapped_column(Float)
    sentiment: Mapped[str] = mapped_column(String(10))
    # Emotion detection is optional, so these can be empty (older rows, or
    # when emotion detection was off or unavailable).
    predicted_emotion: Mapped[str | None] = mapped_column(String(30), nullable=True)
    emotion_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Milestone 3: the language the user wrote in, and the English version that was analyzed
    source_language: Mapped[str | None] = mapped_column(String(5), nullable=True)
    translated_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    user: Mapped["User"] = relationship(back_populates="analyses")
    
    
class Goal(Base):
    """A wellness goal set by a user."""

    __tablename__ = "goals"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="goals")
    
class UsageSession(Base):
    """One visit to MoodMentor, from opening the app until leaving or going idle."""

    __tablename__ = "usage_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    active_seconds: Mapped[int] = mapped_column(default=0)


class DailyUsage(Base):
    """Total active seconds for one user on one day."""

    __tablename__ = "daily_usage"
    __table_args__ = (
        UniqueConstraint("user_id", "usage_date", name="uq_daily_usage_user_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    usage_date: Mapped[date] = mapped_column(Date, index=True)
    total_seconds: Mapped[int] = mapped_column(default=0)


class ActivityUsage(Base):
    """Active seconds for one activity (journal, recommendations...) on one day."""

    __tablename__ = "activity_usage"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "usage_date", "activity", name="uq_activity_usage_user_date_activity"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    usage_date: Mapped[date] = mapped_column(Date, index=True)
    activity: Mapped[str] = mapped_column(String(30))
    seconds: Mapped[int] = mapped_column(default=0)
    
class RecommendationFeedback(Base):
    """A user's choice (accepted or rejected) about one suggested tip for one saved entry."""

    __tablename__ = "recommendation_feedback"
    __table_args__ = (
        UniqueConstraint("user_id", "analysis_id", "tip_id", name="uq_feedback_user_analysis_tip"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id"), index=True)
    tip_id: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(20))
    decision: Mapped[str] = mapped_column(String(10))
    language: Mapped[str | None] = mapped_column(String(5), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    
class AuditLog(Base):
    """A record of one admin action. It never stores journal text."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    admin_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(50))
    detail: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)