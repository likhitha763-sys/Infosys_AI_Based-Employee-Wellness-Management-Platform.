"""Request and response models (schemas) for the MoodMentor API."""

from datetime import date, datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from .emotion import describe_emotion

MAX_TEXT_LENGTH = 10_000  # characters allowed in a single entry
MAX_BATCH_SIZE = 500  # entries allowed in one batch request


class AnalyzeRequest(BaseModel):
    """One text sent by the frontend."""

    text: str = Field(
        ...,
        max_length=MAX_TEXT_LENGTH,
        description="The journal entry, message, or paragraph to analyze.",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [{"text": "I am very happy today. Everything is going well!"}]
        }
    }


class BatchAnalyzeRequest(BaseModel):
    """Several texts sent by the frontend (for example, rows of a CSV file)."""

    texts: list[Annotated[str, Field(max_length=MAX_TEXT_LENGTH)]] = Field(
        ...,
        min_length=1,
        max_length=MAX_BATCH_SIZE,
        description="The entries to analyze, one string per entry.",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "texts": [
                        "I am very happy today. Everything is going well!",
                        "I feel very sad and disappointed today.",
                    ]
                }
            ]
        }
    }


class EmotionScore(BaseModel):
    """One emotion and the model's score for it."""

    emotion: str
    score: float = Field(..., ge=0, le=1)


class AnalyzeResponse(BaseModel):
    """The result for one analyzed text.

    Sentiment (VADER) and emotion (separate model) are different results.
    The emotion fields are empty when emotion detection is off or unavailable.
    """

    original_text: str
    processed_text: str
    positive_score: float = Field(..., ge=0, le=1)
    negative_score: float = Field(..., ge=0, le=1)
    neutral_score: float = Field(..., ge=0, le=1)
    compound_score: float = Field(..., ge=-1, le=1)
    sentiment: Literal["Positive", "Negative", "Neutral"]

    predicted_emotion: str | None = None
    emotion_name: str | None = None
    emotion_emoji: str | None = None
    emotion_confidence: float | None = Field(None, ge=0, le=1)
    top_emotions: list[EmotionScore] | None = None
    emotion_note: str | None = None
    emotion_engine: str | None = None  # "finetuned" or "pretrained"
    safety_alert: bool = False  # True when the text may signal an urgent risk
    source_language: str | None = None  # language the user wrote in: en, hi, mr, te, ta, ml, kn
    translated_text: str | None = None  # English version that was analyzed (non-English entries only)
    translation_truncated: bool = False  # True if only the first part of a long entry was translated
    analysis_id: int | None = None  # id of the saved entry (None when nothing was saved)


class BatchAnalyzeResponse(BaseModel):
    """The results for a batch, in the same order as the request."""

    count: int
    results: list[AnalyzeResponse]

class HelpContact(BaseModel):
    """A place to get help."""

    name: str
    contact: str
    note: str


class ResourceItem(BaseModel):
    """One self-care guide."""

    id: str
    category: str
    title: str
    summary: str
    steps: list[str]


class ResourcesResponse(BaseModel):
    """The Wellness Resources page content."""

    disclaimer: str
    items: list[ResourceItem]
    help_contacts: list[HelpContact]

class GoalCreate(BaseModel):
    """Data sent when adding a goal."""

    title: str = Field(..., max_length=200)
    target_date: date | None = None

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Goal title must not be empty.")
        return value

    model_config = {
        "json_schema_extra": {
            "examples": [{"title": "Walk for 10 minutes every day", "target_date": "2026-12-31"}]
        }
    }


class GoalUpdate(BaseModel):
    """Data sent when marking a goal done or reopening it."""

    completed: bool

class GoalResponse(BaseModel):
    """One goal as shown to the frontend."""

    id: int
    title: str
    target_date: date | None = None
    completed: bool
    created_at: datetime
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}

    @field_validator("created_at", "completed_at")
    @classmethod
    def assume_utc(cls, value):
        """SQLite returns times without a time zone; they are stored in UTC."""
        if value is None:
            return value
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class GoalsResponse(BaseModel):
    """All of a user's goals."""

    total: int
    items: list[GoalResponse]
    
class HealthResponse(BaseModel):
    """Response of the health-check endpoint."""

    status: str
    service: str
    version: str
    
    

class RegisterRequest(BaseModel):
    """Data sent when creating an account."""

    full_name: str = Field(..., max_length=100)
    email: EmailStr
    password: str = Field(..., max_length=128)

    @field_validator("full_name")
    @classmethod
    def name_must_not_be_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Name must not be empty.")
        return value

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "full_name": "Test Student",
                    "email": "student1@example.com",
                    "password": "GoodPass123",
                }
            ]
        }
    }


class LoginRequest(BaseModel):
    """Data sent when logging in."""

    email: EmailStr
    password: str = Field(..., max_length=128)

    model_config = {
        "json_schema_extra": {
            "examples": [{"email": "student1@example.com", "password": "GoodPass123"}]
        }
    }


class UserResponse(BaseModel):
    """A user as shown to the frontend. Never includes the password."""

    id: int
    full_name: str
    email: str
    is_admin: bool = False

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    """Returned after a successful login."""

    access_token: str
    token_type: str = "bearer"
    user: UserResponse
    
    

class AnalysisRecord(AnalyzeResponse):
    """One saved analysis in a user's history."""

    id: int
    created_at: datetime

    model_config = {"from_attributes": True}

    @field_validator("created_at")
    @classmethod
    def assume_utc(cls, value):
        """SQLite returns times without a time zone; they are stored in UTC."""
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

    @model_validator(mode="after")
    def add_emotion_display(self):
        """Saved rows only hold the emotion label; add its name and emoji."""
        if self.predicted_emotion and not self.emotion_name:
            self.emotion_name, self.emotion_emoji = describe_emotion(self.predicted_emotion)
        return self    


class HistoryResponse(BaseModel):
    """A page of a user's saved analyses, newest first."""

    total: int
    items: list[AnalysisRecord]
    


class SentimentCount(BaseModel):
    """How many entries have one sentiment label."""

    sentiment: Literal["Positive", "Neutral", "Negative"]
    count: int
    percent: float


class EmotionCount(BaseModel):
    """How many entries have one detected emotion."""

    emotion: str
    name: str
    emoji: str
    count: int
    percent: float
    is_emotion: bool  # False for "neutral" and "no clear emotion"


class RhythmPoint(BaseModel):
    """One entry on the emotional-rhythm line chart."""

    number: int
    created_at: datetime
    compound_score: float = Field(..., ge=-1, le=1)
    sentiment: Literal["Positive", "Neutral", "Negative"]
    text_preview: str
    emotion_name: str | None = None
    emotion_emoji: str | None = None

    @field_validator("created_at")
    @classmethod
    def assume_utc(cls, value):
        """SQLite returns times without a time zone; they are stored in UTC."""
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class DashboardSummary(BaseModel):
    """The summary cards."""

    total_entries: int
    average_compound: float | None
    most_common_sentiments: list[str]  # more than one means a tie
    entries_with_emotion: int
    most_common_emotions: list[EmotionCount]  # more than one means a tie


class DashboardResponse(BaseModel):
    """Everything the dashboard needs, calculated from saved analyses."""

    summary: DashboardSummary
    sentiment_counts: list[SentimentCount]
    emotion_counts: list[EmotionCount]
    rhythm: list[RhythmPoint]
    
from pydantic import BaseModel


class LanguageUpdate(BaseModel):
    language: str


class LanguageResponse(BaseModel):
    language: str
    name: str
    
from typing import Literal


class ScreenTimeSettingsUpdate(BaseModel):
    enabled: bool


class ScreenTimeHeartbeat(BaseModel):
    activity: Literal["dashboard", "journal", "recommendations", "goals", "other"] = "other"
    
class RecommendRequest(BaseModel):
    """Emotion scores to base suggestions on, e.g. {"sadness": 0.82, "fear": 0.61}."""

    scores: dict[str, float] = Field(..., max_length=40)

    @field_validator("scores")
    @classmethod
    def scores_must_be_valid(cls, value):
        for name, score in value.items():
            if len(name) > 40:
                raise ValueError("Emotion names must be short.")
            if not 0 <= score <= 1:
                raise ValueError("Scores must be between 0 and 1.")
        return value

    model_config = {
        "json_schema_extra": {"examples": [{"scores": {"sadness": 0.9, "fear": 0.6}}]}
    }


class RecommendationItem(BaseModel):
    id: str
    category: str
    emotion: str
    confidence: float = Field(..., ge=0, le=1)
    text: str


class RecommendResponse(BaseModel):
    recommendations: list[RecommendationItem]
    message: str | None = None  # shown when there are no suggestions
    threshold: float
    language: str


class FeedbackRequest(BaseModel):
    analysis_id: int = Field(..., ge=1)
    tip_id: str = Field(..., max_length=40)
    decision: Literal["accepted", "rejected"]


class FeedbackResponse(BaseModel):
    tip_id: str
    decision: str


class FeedbackChoicesResponse(BaseModel):
    choices: dict[str, str]


class CategoryStat(BaseModel):
    category: str
    accepted: int
    rejected: int


class RecommendationStatsResponse(BaseModel):
    accepted: int
    rejected: int
    total: int
    accepted_percent: int | None
    categories: list[CategoryStat]