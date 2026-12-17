"""FastAPI application for MoodMentor.

Routes only receive requests and return responses. Sentiment logic lives in
sentiment.py and account logic in users.py.
"""

import logging
import os
import threading
from datetime import date
from typing import Literal
from contextlib import asynccontextmanager
from pathlib import Path
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .analyses import (
    count_analyses,
    delete_all_analyses,
    list_all_analyses,
    list_analyses,
    save_analyses,
)
from .dashboard import build_dashboard
from .admin import build_admin_stats, list_users, record_audit
from .database import create_tables, get_db
from .models import User
from .schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    BatchAnalyzeRequest,
    BatchAnalyzeResponse,
    DashboardResponse,
    HealthResponse,
    HistoryResponse,
    LoginRequest,
    RegisterRequest,
    ResourcesResponse,
    TokenResponse,
    UserResponse,
    GoalCreate,
    GoalResponse,
    GoalsResponse,
    GoalUpdate,
    LanguageResponse,
    LanguageUpdate,
    ScreenTimeHeartbeat,
    ScreenTimeSettingsUpdate,
    FeedbackChoicesResponse, 
    FeedbackRequest, 
    FeedbackResponse, 
    RecommendRequest,
    RecommendResponse, 
    RecommendationStatsResponse,
)
from .security import (
    SecurityConfigError,
    TokenError,
    WeakPasswordError,
    check_secret_key,
    create_access_token,
    decode_access_token,
)
from .emotion import attach_emotions, last_engine,  warm_up
from .sentiment import EmptyTextError, NLPResourceError, analyze_batch, analyze_text
from .users import (
    EmailAlreadyRegisteredError,
    authenticate_user,
    create_user,
    get_user_by_id,
    UnsupportedLanguageError,
    set_preferred_language,
)
from .i18n import (
    DEFAULT_LANGUAGE,
    SUPPORTED_LANGUAGES,
    get_translations,
    is_supported,
)
from .screen_time import (
    InvalidMonthError,
    delete_usage,
    get_month,
    get_today,
    record_heartbeat,
    set_consent,
)
from .recommendations import recommend as recommend_tips
from .rec_feedback import (
    AnalysisNotFoundError,
    UnknownTipError,
    get_choices,
    get_stats,
    save_feedback,
)
from .safety import check_urgent
from .translation import (
    TranslationError,
    TranslationUnavailableError,
    UnsupportedTextError,
    detect_language,
    prepare_text,
)
from .goals import (
    GoalLimitError,
    GoalNotFoundError,
    create_goal,
    delete_all_goals,
    delete_goal,
    list_goals,
    set_goal_completed,
)
from .resources import get_resources

# Read settings from backend/.env if the file exists.
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("moodmentor")

APP_VERSION = "1.1.0"


@asynccontextmanager
async def lifespan(app):
    """Runs once when the API starts."""
    create_tables()
    try:
        check_secret_key()
    except SecurityConfigError as exc:
        logger.error("Login is disabled until this is fixed: %s", exc)
     # Load the emotion model in the background so the first request is fast.
    threading.Thread(target=warm_up, daemon=True).start()
    yield


def get_allowed_origins():
    """Frontend addresses allowed to call this API (comma-separated in .env)."""
    raw = os.getenv("FRONTEND_ORIGINS", "http://localhost:8501,http://127.0.0.1:8501")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


app = FastAPI(
    title="MoodMentor API",
    description=(
        "Text-sentiment analysis with user accounts. "
        "Scores are produced by VADER and are not a clinical diagnosis."
    ),
    version=APP_VERSION,
    lifespan=lifespan,
)

# Only the local Streamlit frontend may call the API from a browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.exception_handler(RequestValidationError)
async def handle_invalid_request(request, exc):
    """Return a short, safe message instead of FastAPI's long default."""
    problems = []
    for error in exc.errors()[:3]:
        location = ".".join(str(part) for part in error["loc"] if part != "body")
        message = error["msg"]
        problems.append(f"{location}: {message}" if location else message)
    return JSONResponse(
        status_code=422,
        content={"detail": "Invalid request. " + "; ".join(problems)},
    )


def run_analysis(function, *arguments):
    """Run an analysis function and turn its errors into HTTP errors."""
    try:
        return function(*arguments)
    except EmptyTextError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except NLPResourceError as exc:
        logger.error("Missing NLP resource: %s", exc)
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception:
        # Full details go to the server log only, never to the user.
        logger.exception("Unexpected error while analyzing text")
        raise HTTPException(
            status_code=500,
            detail="Something went wrong while analyzing the text. Please try again.",
        )

URGENT_HELP_TEXT = (
    " If you are in immediate danger, call 112 (India) now. You can also talk to "
    "someone free of charge at any hour: Tele-MANAS on 14416 or 1-800-891-4416."
)


def translation_failure(status_code, detail, text):
    """An HTTP error for a failed translation.

    If the text may signal an urgent risk, the help numbers are added, so a person
    in crisis is never left with only an error message.
    """
    if check_urgent(text):
        detail = detail + URGENT_HELP_TEXT
    return HTTPException(status_code=status_code, detail=detail)


def run_translation(text, preferred_language):
    """Translate non-English text and turn its errors into HTTP errors."""
    try:
        return prepare_text(text, preferred_language)
    except UnsupportedTextError as exc:
        raise translation_failure(400, str(exc), text)
    except TranslationUnavailableError as exc:
        logger.error("Translation unavailable: %s", exc)
        raise translation_failure(503, str(exc), text)
    except TranslationError as exc:
        logger.error("Translation failed: %s", exc)
        raise translation_failure(
            500, "The text could not be translated. Please try again.", text
        )
    except Exception:
        logger.exception("Unexpected error while translating text")
        raise translation_failure(
            500, "Something went wrong while translating the text. Please try again.", text
        )


# ---------------------------------------------------------------------------
# Login check (used by routes that need a logged-in user)
# ---------------------------------------------------------------------------

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    """Return the logged-in user, or raise 401."""
    not_logged_in = HTTPException(
        status_code=401,
        detail="You are not logged in, or your session has expired. Please log in again.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise not_logged_in

    try:
        user_id = decode_access_token(credentials.credentials)
    except TokenError:
        raise not_logged_in
    except SecurityConfigError as exc:
        logger.error("Security configuration problem: %s", exc)
        raise HTTPException(
            status_code=500, detail="The server is not configured correctly."
        )

    user = get_user_by_id(db, user_id)
    if user is None:
        raise not_logged_in
    return user

def require_admin(current_user: User = Depends(get_current_user)):
    """Return the logged-in user only if they are an admin, otherwise raise 403."""
    if not bool(current_user.is_admin):
        raise HTTPException(status_code=403, detail="Admin access is required.")
    return current_user

# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


@app.get("/", response_model=HealthResponse, tags=["Health"])
@app.get("/health", response_model=HealthResponse, tags=["Health"])
def health_check():
    """Check that the API is running."""
    return {"status": "ok", "service": "MoodMentor API", "version": APP_VERSION}


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------


@app.post(
    "/api/auth/register",
    response_model=UserResponse,
    status_code=201,
    tags=["Accounts"],
)
def register(request: RegisterRequest, db: Session = Depends(get_db)):
    """Create a new account."""
    try:
        return create_user(db, request.full_name, request.email, request.password)
    except WeakPasswordError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except EmailAlreadyRegisteredError:
        raise HTTPException(
            status_code=409, detail="An account with this email already exists."
        )
    except Exception:
        logger.exception("Unexpected error while registering a user")
        raise HTTPException(
            status_code=500,
            detail="Something went wrong while creating the account. Please try again.",
        )


@app.post("/api/auth/login", response_model=TokenResponse, tags=["Accounts"])
def login(request: LoginRequest, db: Session = Depends(get_db)):
    """Check the email and password and return a login token."""
    try:
        user = authenticate_user(db, request.email, request.password)
    except Exception:
        logger.exception("Unexpected error during login")
        raise HTTPException(
            status_code=500, detail="Something went wrong. Please try again."
        )

    if user is None:
        raise HTTPException(status_code=401, detail="Incorrect email or password.")

    try:
        token = create_access_token(user.id)
    except SecurityConfigError as exc:
        logger.error("Cannot create login token: %s", exc)
        raise HTTPException(
            status_code=500, detail="Login is temporarily unavailable. Please try again later."
        )

    return {"access_token": token, "token_type": "bearer", "user": user}


@app.get("/api/auth/me", response_model=UserResponse, tags=["Accounts"])
def read_current_user(current_user: User = Depends(get_current_user)):
    """Return the logged-in user. Requires a login token."""
    return current_user

# ---------------------------------------------------------------------------
# Language
# ---------------------------------------------------------------------------


def language_payload(code):
    """The user's language code plus its name, falling back to English."""
    if not is_supported(code or ""):
        code = DEFAULT_LANGUAGE
    return {"language": code, "name": SUPPORTED_LANGUAGES[code]}


@app.get("/api/languages", tags=["Language"])
def list_languages():
    """All languages that can be chosen. No login needed (the login page uses it)."""
    return {
        "default": DEFAULT_LANGUAGE,
        "languages": [
            {"code": code, "name": name} for code, name in SUPPORTED_LANGUAGES.items()
        ],
    }


@app.get("/api/translations/{code}", tags=["Language"])
def read_translations(code: str):
    """All interface texts for one language. No login needed."""
    code = code.strip().lower()
    if not is_supported(code):
        raise HTTPException(status_code=404, detail="Language not supported.")
    return {"language": code, "texts": get_translations(code)}


@app.get("/api/settings/language", response_model=LanguageResponse, tags=["Language"])
def read_language(current_user: User = Depends(get_current_user)):
    """Return the logged-in user's saved language."""
    return language_payload(current_user.preferred_language)


@app.patch("/api/settings/language", response_model=LanguageResponse, tags=["Language"])
def update_language(
    request: LanguageUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save the logged-in user's language."""
    try:
        user = set_preferred_language(db, current_user, request.language)
    except UnsupportedLanguageError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        db.rollback()
        logger.exception("Could not save the language")
        raise HTTPException(
            status_code=500, detail="The language could not be saved. Please try again."
        )
    return language_payload(user.preferred_language)

# ---------------------------------------------------------------------------
# Sentiment analysis (login required; every result is saved)
# ---------------------------------------------------------------------------


def save_or_fail(db, user, results):
    """Save results for the user. Turns database errors into a safe 500."""
    try:
        return save_analyses(db, user.id, results)
    except Exception:
        db.rollback()
        logger.exception("Could not save analysis results")
        raise HTTPException(
            status_code=500,
            detail=(
                "The text was analyzed, but the result could not be saved. "
                "Please try again."
            ),
        )


@app.post("/api/analyze", response_model=AnalyzeResponse, tags=["Sentiment"])
def analyze(
    request: AnalyzeRequest,
    save: bool = Query(True, description="Set to false to analyze without saving the result."),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Analyze one text. Hindi, Marathi, Telugu, Tamil, Malayalam and Kannada text is
    translated to English first. The result is saved unless save=false."""
    original_text = request.text
    prepared = run_translation(original_text, current_user.preferred_language)

    result = run_analysis(analyze_text, prepared.english_text)
    [result] = attach_emotions([result])

    # The models read the English text; the user's own words are what is stored and shown.
    result["original_text"] = original_text
    result["source_language"] = prepared.source_language
    result["translated_text"] = prepared.english_text if prepared.translated else None
    result["translation_truncated"] = prepared.truncated

    saved = save_or_fail(db, current_user, [result]) if save else None
    result["analysis_id"] = saved[0].id if saved else None
    result["emotion_engine"] = last_engine() if result.get("predicted_emotion") else None
    result["safety_alert"] = check_urgent(original_text) or check_urgent(prepared.english_text)
    return result


@app.post(
    "/api/analyze/batch", response_model=BatchAnalyzeResponse, tags=["Sentiment"]
)
def analyze_multiple(
    request: BatchAnalyzeRequest,
    save: bool = Query(True, description="Set to false to analyze without saving the results."),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Analyze several texts. Results are saved unless save=false."""
    for position, text in enumerate(request.texts, start=1):
        if detect_language(text, current_user.preferred_language) != "en":
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Entry {position} is not in English. Uploads support English text "
                    "only for now. Please analyze other languages one entry at a time."
                ),
            )
    results = run_analysis(analyze_batch, request.texts)
    results = attach_emotions(results)
    if save:
        save_or_fail(db, current_user, results)
    engine = last_engine()
    for item in results:
        item["emotion_engine"] = engine if item.get("predicted_emotion") else None
        item["safety_alert"] = check_urgent(item["original_text"])
    return {"count": len(results), "results": results}

def history_filters(
    q: str | None = Query(None, max_length=100, description="Search inside your own entries."),
    sentiment: Literal["Positive", "Neutral", "Negative"] | None = Query(None),
    emotion: str | None = Query(None, max_length=30, description="For example: joy, sadness, fear."),
    date_from: date | None = Query(None, description="First day to include (YYYY-MM-DD)."),
    date_to: date | None = Query(None, description="Last day to include (YYYY-MM-DD)."),
):
    """Optional search and filters for the history routes."""
    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            status_code=400, detail="The start date must not be after the end date."
        )
    return {
        "query": q,
        "sentiment": sentiment,
        "emotion": emotion,
        "date_from": date_from,
        "date_to": date_to,
    }


@app.get("/api/history", response_model=HistoryResponse, tags=["Sentiment"])
def history(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    filters: dict = Depends(history_filters),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the logged-in user's saved analyses, newest first.

    Optional search and filters narrow the list; `total` counts the matches.
    """
    try:
        return {
            "total": count_analyses(db, current_user.id, **filters),
            "items": list_analyses(db, current_user.id, limit, offset, **filters),
        }
    except Exception:
        logger.exception("Could not read analysis history")
        raise HTTPException(
            status_code=500,
            detail="Your history could not be loaded. Please try again.",
        )


@app.get("/api/history/export", response_model=HistoryResponse, tags=["Privacy"])
def export_history(
    filters: dict = Depends(history_filters),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return every saved analysis of the logged-in user (a copy of their data).

    With the optional search and filters, only the matching entries are returned.
    """
    try:
        items = list_all_analyses(db, current_user.id, **filters)
        return {"total": len(items), "items": items}
    except Exception:
        logger.exception("Could not export analysis history")
        raise HTTPException(
            status_code=500,
            detail="Your data could not be exported. Please try again.",
        )

@app.delete("/api/history", tags=["Privacy"])
def delete_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Permanently delete every saved analysis of the logged-in user."""
    try:
        deleted = delete_all_analyses(db, current_user.id)
    except Exception:
        db.rollback()
        logger.exception("Could not delete analysis history")
        raise HTTPException(
            status_code=500,
            detail="Your saved analyses could not be deleted. Please try again.",
        )
    return {"deleted": deleted}
        
        

# ---------------------------------------------------------------------------
# Dashboard (login required)
# ---------------------------------------------------------------------------


@app.get("/api/dashboard", response_model=DashboardResponse, tags=["Dashboard"])
def dashboard(
    rhythm_limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Summary numbers and chart data for the logged-in user's saved analyses."""
    try:
        return build_dashboard(db, current_user.id, rhythm_limit)
    except Exception:
        logger.exception("Could not build the dashboard")
        raise HTTPException(
            status_code=500,
            detail="Your dashboard could not be loaded. Please try again.",
        )

@app.get("/api/resources", response_model=ResourcesResponse, tags=["Resources"])
def read_resources(current_user: User = Depends(get_current_user)):
    """Fixed wellness resources and help contacts, in the user's saved language."""
    return get_resources(current_user.preferred_language)     


# ---------------------------------------------------------------------------
# Wellness goals (login required)
# ---------------------------------------------------------------------------


@app.get("/api/goals", response_model=GoalsResponse, tags=["Goals"])
def read_goals(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the logged-in user's goals."""
    try:
        items = list_goals(db, current_user.id)
        return {"total": len(items), "items": items}
    except Exception:
        logger.exception("Could not read goals")
        raise HTTPException(
            status_code=500, detail="Your goals could not be loaded. Please try again."
        )


@app.post("/api/goals", response_model=GoalResponse, status_code=201, tags=["Goals"])
def add_goal(
    request: GoalCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Add a goal for the logged-in user."""
    try:
        return create_goal(db, current_user.id, request.title, request.target_date)
    except (ValueError, GoalLimitError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        db.rollback()
        logger.exception("Could not save a goal")
        raise HTTPException(
            status_code=500, detail="The goal could not be saved. Please try again."
        )


@app.patch("/api/goals/{goal_id}", response_model=GoalResponse, tags=["Goals"])
def update_goal(
    goal_id: int,
    request: GoalUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mark one of the user's goals as done, or reopen it."""
    try:
        return set_goal_completed(db, current_user.id, goal_id, request.completed)
    except GoalNotFoundError:
        raise HTTPException(status_code=404, detail="Goal not found.")
    except Exception:
        db.rollback()
        logger.exception("Could not update a goal")
        raise HTTPException(
            status_code=500, detail="The goal could not be updated. Please try again."
        )


@app.delete("/api/goals/{goal_id}", tags=["Goals"])
def remove_goal(
    goal_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete one of the user's goals."""
    try:
        delete_goal(db, current_user.id, goal_id)
    except GoalNotFoundError:
        raise HTTPException(status_code=404, detail="Goal not found.")
    except Exception:
        db.rollback()
        logger.exception("Could not delete a goal")
        raise HTTPException(
            status_code=500, detail="The goal could not be deleted. Please try again."
        )
    return {"deleted": 1}


@app.delete("/api/goals", tags=["Goals"])
def remove_all_goals(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete every goal of the logged-in user."""
    try:
        deleted = delete_all_goals(db, current_user.id)
    except Exception:
        db.rollback()
        logger.exception("Could not delete goals")
        raise HTTPException(
            status_code=500, detail="Your goals could not be deleted. Please try again."
        )
    return {"deleted": deleted}   

# ---------------------------------------------------------------------------
# Screen time (login required; tracking only happens after the user opts in)
# ---------------------------------------------------------------------------


@app.get("/api/screen-time/settings", tags=["Screen time"])
def read_screen_time_settings(current_user: User = Depends(get_current_user)):
    """Whether screen-time tracking is switched on for the logged-in user."""
    return {
        "enabled": bool(current_user.screen_time_consent),
        "consent_at": current_user.screen_time_consent_at,
    }


@app.patch("/api/screen-time/settings", tags=["Screen time"])
def update_screen_time_settings(
    request: ScreenTimeSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Opt in to or out of screen-time tracking."""
    try:
        user = set_consent(db, current_user, request.enabled)
    except Exception:
        db.rollback()
        logger.exception("Could not save the screen-time setting")
        raise HTTPException(
            status_code=500, detail="The setting could not be saved. Please try again."
        )
    return {"enabled": bool(user.screen_time_consent), "consent_at": user.screen_time_consent_at}


@app.post("/api/screen-time/heartbeat", tags=["Screen time"])
def screen_time_heartbeat(
    request: ScreenTimeHeartbeat,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The frontend calls this while the user is active. Ignored if tracking is off."""
    try:
        return record_heartbeat(db, current_user, request.activity)
    except Exception:
        db.rollback()
        logger.exception("Could not record screen time")
        raise HTTPException(
            status_code=500, detail="Screen time could not be recorded."
        )


@app.get("/api/screen-time/today", tags=["Screen time"])
def read_screen_time_today(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Today's screen time for the logged-in user."""
    try:
        return get_today(db, current_user)
    except Exception:
        logger.exception("Could not read today's screen time")
        raise HTTPException(
            status_code=500, detail="Your screen time could not be loaded. Please try again."
        )

@app.get("/api/screen-time/month", tags=["Screen time"])
def read_screen_time_month(
    year: int | None = Query(None, ge=2020, le=2100),
    month: int | None = Query(None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Monthly screen-time analytics (current month if year and month are left out)."""
    try:
        return get_month(db, current_user, year, month)
    except InvalidMonthError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        logger.exception("Could not build the monthly screen time")
        raise HTTPException(
            status_code=500,
            detail="Your monthly screen time could not be loaded. Please try again.",
        )

@app.delete("/api/screen-time", tags=["Screen time"])
def remove_screen_time(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Permanently delete all of the logged-in user's screen-time records."""
    try:
        return {"deleted": delete_usage(db, current_user.id)}
    except Exception:
        db.rollback()
        logger.exception("Could not delete screen time")
        raise HTTPException(
            status_code=500, detail="Your screen-time records could not be deleted."
        )
        
# ---------------------------------------------------------------------------
# Recommendations (login required)
# ---------------------------------------------------------------------------


@app.post("/api/recommend", response_model=RecommendResponse, tags=["Recommendations"])
def recommend_for_scores(
    request: RecommendRequest,
    current_user: User = Depends(get_current_user),
):
    """Supportive suggestions for emotion scores, in the user's saved language."""
    language = current_user.preferred_language
    if not is_supported(language or ""):
        language = DEFAULT_LANGUAGE
    return {**recommend_tips(request.scores, language), "language": language}


@app.post("/api/recommend/feedback", response_model=FeedbackResponse, tags=["Recommendations"])
def give_recommendation_feedback(
    request: FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Record that the user accepted or rejected a suggestion for one of their saved entries."""
    try:
        row = save_feedback(
            db, current_user, request.analysis_id, request.tip_id,
            request.decision, current_user.preferred_language,
        )
    except UnknownTipError:
        raise HTTPException(status_code=400, detail="Unknown suggestion.")
    except AnalysisNotFoundError:
        raise HTTPException(status_code=404, detail="Entry not found.")
    except Exception:
        db.rollback()
        logger.exception("Could not save a suggestion choice")
        raise HTTPException(
            status_code=500, detail="Your choice could not be saved. Please try again."
        )
    return {"tip_id": row.tip_id, "decision": row.decision}


@app.get(
    "/api/recommend/feedback/{analysis_id}",
    response_model=FeedbackChoicesResponse,
    tags=["Recommendations"],
)
def read_recommendation_choices(
    analysis_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The user's earlier choices for one entry (empty for an entry that is not theirs)."""
    try:
        return {"choices": get_choices(db, current_user.id, analysis_id)}
    except Exception:
        logger.exception("Could not read suggestion choices")
        raise HTTPException(
            status_code=500, detail="Your choices could not be loaded. Please try again."
        )


@app.get(
    "/api/recommend/stats",
    response_model=RecommendationStatsResponse,
    tags=["Recommendations"],
)
def read_recommendation_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Accepted and rejected suggestion counts for the logged-in user."""
    try:
        return get_stats(db, current_user.id)
    except Exception:
        logger.exception("Could not read suggestion statistics")
        raise HTTPException(
            status_code=500, detail="Your statistics could not be loaded. Please try again."
        )
        
# ---------------------------------------------------------------------------
# Admin (admin accounts only; counts only, never journal text)
# ---------------------------------------------------------------------------


@app.get("/api/admin/stats", tags=["Admin"])
def admin_stats(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """App-wide counts. Every view is written to the audit log first."""
    try:
        record_audit(db, admin, "view_stats")
        return build_admin_stats(db)
    except Exception:
        db.rollback()
        logger.exception("Could not build the admin statistics")
        raise HTTPException(
            status_code=500,
            detail="The statistics could not be loaded. Please try again.",
        )
        
@app.get("/api/admin/users", tags=["Admin"])
def admin_users(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    q: str | None = Query(None, max_length=100, description="Search names and emails."),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Account details of all users (no journal text). Every view is audited first."""
    try:
        record_audit(db, admin, "view_users")  # the search text is not stored
        return list_users(db, limit, offset, q)
    except Exception:
        db.rollback()
        logger.exception("Could not build the admin user list")
        raise HTTPException(
            status_code=500,
            detail="The user list could not be loaded. Please try again.",
        )