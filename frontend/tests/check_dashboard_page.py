"""Draw the whole dashboard page with sample data (no backend needed).

This catches mistakes in how the page's parts are connected, such as a function
called with the wrong arguments. Run from the project root:
    python frontend/tests/check_dashboard_page.py
"""

import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"

SCRIPT = '''
import sys
sys.path.insert(0, r"FRONTEND_PATH")
import api_client
import dashboard_page

EMOTIONS = [
    {"emotion": "joy", "name": "Happiness", "emoji": "J", "count": 3, "percent": 75.0, "is_emotion": True},
    {"emotion": "sadness", "name": "Sadness", "emoji": "S", "count": 1, "percent": 25.0, "is_emotion": True},
]
SAMPLE = {
    "summary": {
        "total_entries": 4,
        "average_compound": 0.1,
        "most_common_sentiments": ["Positive"],
        "entries_with_emotion": 4,
        "most_common_emotions": EMOTIONS[:1],
    },
    "sentiment_counts": [
        {"sentiment": "Positive", "count": 3, "percent": 75.0},
        {"sentiment": "Negative", "count": 1, "percent": 25.0},
    ],
    "emotion_counts": EMOTIONS,
    "rhythm": [
        {"number": 1, "created_at": "2026-12-01T10:00:00+00:00", "compound_score": 0.5,
         "sentiment": "Positive", "text_preview": "a", "emotion_name": "Happiness", "emotion_emoji": "J"},
        {"number": 2, "created_at": "2026-12-02T10:00:00+00:00", "compound_score": -0.5,
         "sentiment": "Negative", "text_preview": "b", "emotion_name": "Sadness", "emotion_emoji": "S"},
    ],
}

api_client.get_dashboard = lambda token, limit: (SAMPLE, None)
api_client.get_translations = lambda code: (None, "offline")
api_client.get_recommendation_stats = lambda token: (
    {"accepted": 0, "rejected": 0, "total": 0, "accepted_percent": None, "categories": []}, None
)

dashboard_page.render_mood_dashboard()
'''.replace("FRONTEND_PATH", str(FRONTEND))

failures = []


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


def main():
    app = AppTest.from_string(SCRIPT, default_timeout=60)
    app.session_state["token"] = "test"
    app.run()

    check("the dashboard draws without an exception", not app.exception)
    if app.exception:
        for item in app.exception:
            print("   ", getattr(item, "message", item))

    markdown = [str(element.value) for element in app.markdown]
    captions = [str(element.value) for element in app.caption]
    check("the Emotions detected heading is drawn", "#### Emotions detected" in markdown)
    check("the emotion cards are drawn", "### J" in markdown and "### S" in markdown)
    check("the emotion names are drawn on their own", "**Happiness**" in markdown and "**Sadness**" in markdown)
    check("the page continues to the recent entries", "#### Recent journal entries" in markdown)
    check("the recent entries table is drawn", len(app.dataframe) >= 1)
    check("no code or dictionary text appears", not any("{'" in text for text in markdown + captions))

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()