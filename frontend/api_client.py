"""Talking to the MoodMentor backend: HTTP requests only, no screen code."""

import os
from pathlib import Path

import requests
from dotenv import load_dotenv

# Read settings from frontend/.env if the file exists.
load_dotenv(Path(__file__).resolve().parent / ".env")

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
HEALTH_URL = f"{API_BASE_URL}/health"
REGISTER_URL = f"{API_BASE_URL}/api/auth/register"
LOGIN_URL = f"{API_BASE_URL}/api/auth/login"
ANALYZE_URL = f"{API_BASE_URL}/api/analyze"
BATCH_URL = f"{API_BASE_URL}/api/analyze/batch"
HISTORY_URL = f"{API_BASE_URL}/api/history"
DASHBOARD_URL = f"{API_BASE_URL}/api/dashboard"
EXPORT_URL = f"{API_BASE_URL}/api/history/export"
GOALS_URL = f"{API_BASE_URL}/api/goals"
RESOURCES_URL = f"{API_BASE_URL}/api/resources"
RECOMMEND_URL = f"{API_BASE_URL}/api/recommend"
RECOMMEND_FEEDBACK_URL = f"{RECOMMEND_URL}/feedback"
RECOMMEND_STATS_URL = f"{RECOMMEND_URL}/stats"
LANGUAGES_URL = f"{API_BASE_URL}/api/languages"
TRANSLATIONS_URL = f"{API_BASE_URL}/api/translations"
LANGUAGE_SETTING_URL = f"{API_BASE_URL}/api/settings/language"
SCREEN_TIME_URL = f"{API_BASE_URL}/api/screen-time"
SCREEN_TIME_SETTINGS_URL = f"{SCREEN_TIME_URL}/settings"
SCREEN_TIME_HEARTBEAT_URL = f"{SCREEN_TIME_URL}/heartbeat"
SCREEN_TIME_TODAY_URL = f"{SCREEN_TIME_URL}/today"
SCREEN_TIME_MONTH_URL = f"{SCREEN_TIME_URL}/month"
ADMIN_STATS_URL = f"{API_BASE_URL}/api/admin/stats"
ADMIN_USERS_URL = f"{API_BASE_URL}/api/admin/users"


REQUEST_TIMEOUT = 30  # seconds
BATCH_TIMEOUT = 120  # seconds
MAX_BATCH_SIZE = 500  # entries per request (must match the backend)
BACKEND_START_COMMAND = "python -m uvicorn backend.app.main:app --reload --port 8000"

# For these status codes the backend sends a message meant for the user.
MESSAGE_STATUSES = {400, 401, 403, 404, 409, 500, 503}


class SessionExpiredError(Exception):
    """Raised when the backend rejects the login token (missing or expired)."""


def backend_is_online():
    """Quick check of the backend health endpoint."""
    try:
        return requests.get(HEALTH_URL, timeout=3).status_code == 200
    except requests.exceptions.RequestException:
        return False


def get_error_message(response):
    """Turn an error response from the backend into a friendly message."""
    if response.status_code in MESSAGE_STATUSES:
        try:
            detail = response.json().get("detail")
        except (ValueError, AttributeError):
            detail = None
        if isinstance(detail, str) and detail:
            return detail
    if response.status_code == 422:
        return "Some of the details you entered were not accepted. Please check them and try again."
    return "The backend had a problem handling this request. Please try again."


def send_request(method, url, token=None, payload=None, params=None, timeout=REQUEST_TIMEOUT):
    """Send a request to the backend. Returns (data, error_message); one is None.

    Raises SessionExpiredError if a login token was sent and was rejected.
    """
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        response = requests.request(
            method, url, json=payload, params=params, headers=headers, timeout=timeout
        )
    except requests.exceptions.ConnectionError:
        return None, (
            f"Cannot reach the backend at {API_BASE_URL}. "
            f"Please start it and try again. Command: {BACKEND_START_COMMAND}"
        )
    except requests.exceptions.Timeout:
        return None, "The backend took too long to respond. Please try again."
    except requests.exceptions.RequestException:
        return None, "Something went wrong while contacting the backend."

    if response.status_code == 401 and token:
        raise SessionExpiredError()

    if response.status_code in (200, 201):
        try:
            return response.json(), None
        except ValueError:
            return None, "The backend returned a response that could not be read."

    return None, get_error_message(response)


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------


def register_user(full_name, email, password):
    """Create an account. Returns (user, error_message)."""
    payload = {"full_name": full_name, "email": email, "password": password}
    return send_request("POST", REGISTER_URL, payload=payload)


def login_user(email, password):
    """Log in. Returns ({access_token, token_type, user}, error_message)."""
    return send_request("POST", LOGIN_URL, payload={"email": email, "password": password})


# ---------------------------------------------------------------------------
# Analysis (login required)
# ---------------------------------------------------------------------------


def analyze_text(token, text, save=True):
    """Analyze one text. With save=False nothing is stored. Returns (result, error).

    Translating a long entry can take a while, so this waits longer than usual.
    """
    return send_request(
        "POST", ANALYZE_URL, token=token, payload={"text": text},
        params={"save": str(save).lower()}, timeout=BATCH_TIMEOUT,
    )


def analyze_batch(token, texts, save=True):
    """Analyze many texts in chunks the backend accepts.

    Returns (list_of_results, error_message).
    """
    all_results = []
    for start in range(0, len(texts), MAX_BATCH_SIZE):
        chunk = texts[start : start + MAX_BATCH_SIZE]
        data, error = send_request(
            "POST", BATCH_URL, token=token, payload={"texts": chunk},
            params={"save": str(save).lower()}, timeout=BATCH_TIMEOUT,
        )
        if error:
            return None, error
        all_results.extend(data["results"])
    return all_results, None


def get_history(token, limit, offset):
    """Fetch one page of the user's saved analyses. Returns ({total, items}, error)."""
    return send_request(
        "GET", HISTORY_URL, token=token, params={"limit": limit, "offset": offset}
    )
    
    
def get_dashboard(token, rhythm_limit=50):
    """Fetch the dashboard numbers. Returns (data, error_message)."""
    return send_request(
        "GET", DASHBOARD_URL, token=token, params={"rhythm_limit": rhythm_limit}
    )
    
def export_history(token):
    """Fetch every saved analysis of the user. Returns ({total, items}, error)."""
    return send_request("GET", EXPORT_URL, token=token, timeout=BATCH_TIMEOUT)


def delete_history(token):
    """Delete every saved analysis of the user. Returns ({deleted}, error)."""
    return send_request("DELETE", HISTORY_URL, token=token)

def get_goals(token):
    """Fetch the user's goals. Returns ({total, items}, error)."""
    return send_request("GET", GOALS_URL, token=token)


def add_goal(token, title, target_date=None):
    """Add a goal. target_date is a datetime.date or None. Returns (goal, error)."""
    payload = {"title": title, "target_date": target_date.isoformat() if target_date else None}
    return send_request("POST", GOALS_URL, token=token, payload=payload)


def set_goal_completed(token, goal_id, completed):
    """Mark a goal done or reopen it. Returns (goal, error)."""
    return send_request(
        "PATCH", f"{GOALS_URL}/{goal_id}", token=token, payload={"completed": bool(completed)}
    )


def delete_goal(token, goal_id):
    """Delete one goal. Returns ({deleted}, error)."""
    return send_request("DELETE", f"{GOALS_URL}/{goal_id}", token=token)


def delete_all_goals(token):
    """Delete every goal of the user. Returns ({deleted}, error)."""
    return send_request("DELETE", GOALS_URL, token=token)


def get_resources(token):
    """Fetch the wellness resources and help contacts. Returns (data, error)."""
    return send_request("GET", RESOURCES_URL, token=token)

# ---------------------------------------------------------------------------
# Language
# ---------------------------------------------------------------------------


def get_languages():
    """Fetch the languages that can be chosen. No login needed."""
    return send_request("GET", LANGUAGES_URL)


def get_translations(code):
    """Fetch every interface text for one language. No login needed."""
    return send_request("GET", f"{TRANSLATIONS_URL}/{code}")


def get_user_language(token):
    """Fetch the logged-in user's saved language. Returns ({language, name}, error)."""
    return send_request("GET", LANGUAGE_SETTING_URL, token=token)


def set_user_language(token, code):
    """Save the logged-in user's language. Returns ({language, name}, error)."""
    return send_request("PATCH", LANGUAGE_SETTING_URL, token=token, payload={"language": code})

# ---------------------------------------------------------------------------
# Screen time
# ---------------------------------------------------------------------------


def get_screen_time_settings(token):
    """Is tracking switched on? Returns ({enabled, consent_at}, error)."""
    return send_request("GET", SCREEN_TIME_SETTINGS_URL, token=token)


def set_screen_time_enabled(token, enabled):
    """Opt in or out. Returns ({enabled, consent_at}, error)."""
    return send_request(
        "PATCH", SCREEN_TIME_SETTINGS_URL, token=token, payload={"enabled": bool(enabled)}
    )


def send_heartbeat(token, activity):
    """Tell the backend the user is active. Returns ({tracking, ...}, error)."""
    return send_request(
        "POST", SCREEN_TIME_HEARTBEAT_URL, token=token, payload={"activity": activity}, timeout=10
    )


def get_screen_time_today(token):
    """Today's usage. Returns (data, error)."""
    return send_request("GET", SCREEN_TIME_TODAY_URL, token=token)


def get_screen_time_month(token, year=None, month=None):
    """One month of usage (the current month if year and month are left out)."""
    params = {"year": year, "month": month} if year and month else None
    return send_request("GET", SCREEN_TIME_MONTH_URL, token=token, params=params)


def delete_screen_time(token):
    """Delete all of the user's screen-time records. Returns ({deleted}, error)."""
    return send_request("DELETE", SCREEN_TIME_URL, token=token)

# ---------------------------------------------------------------------------
# Recommendations
# ---------------------------------------------------------------------------


def get_recommendations(token, scores):
    """Suggestions for emotion scores, in the user's language. Returns (data, error)."""
    return send_request("POST", RECOMMEND_URL, token=token, payload={"scores": scores})


def send_recommendation_feedback(token, analysis_id, tip_id, decision):
    """Record 'accepted' or 'rejected' for one tip on one saved entry. Returns (data, error)."""
    return send_request(
        "POST", RECOMMEND_FEEDBACK_URL, token=token,
        payload={"analysis_id": analysis_id, "tip_id": tip_id, "decision": decision},
    )


def get_recommendation_choices(token, analysis_id):
    """The user's earlier choices for one entry. Returns ({choices}, error)."""
    return send_request("GET", f"{RECOMMEND_FEEDBACK_URL}/{int(analysis_id)}", token=token)


def get_recommendation_stats(token):
    """Accepted and rejected counts. Returns (data, error)."""
    return send_request("GET", RECOMMEND_STATS_URL, token=token)

# ---------------------------------------------------------------------------
# Admin (admin accounts only)
# ---------------------------------------------------------------------------


def get_admin_stats(token):
    """App-wide counts. Returns (data, error_message)."""
    return send_request("GET", ADMIN_STATS_URL, token=token)

def get_admin_users(token, limit, offset, query=None):
    """One page of the admin user list. Returns ({total, items}, error_message)."""
    params = {"limit": limit, "offset": offset}
    if query:
        params["q"] = query
    return send_request("GET", ADMIN_USERS_URL, token=token, params=params)