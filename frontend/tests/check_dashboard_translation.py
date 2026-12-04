"""Check the translated dashboard page.

1. The helper functions still give the same English output.
2. Every dashboard text that has a translation exists in all seven languages,
   with matching {placeholders}.
Run from the project root:
    python frontend/tests/check_dashboard_translation.py
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "frontend"))

import dashboard_page as page  # noqa: E402

LANGUAGES = ("en", "hi", "te", "ta", "ml", "kn", "mr")
failures = []


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


def load(code):
    path = ROOT / "backend" / "app" / "locales" / f"{code}.json"
    return json.loads(path.read_text(encoding="utf-8-sig"))


def placeholders(text):
    return set(re.findall(r"\{(\w+)\}", text))


def main():
    # --- English output is unchanged ---
    check("no sentiment leader gives a dash", page.describe_sentiment_leaders([]) == "—")
    check("one sentiment leader", page.describe_sentiment_leaders(["Positive"]) == "Positive")
    check(
        "a tie lists both, in English",
        page.describe_sentiment_leaders(["Positive", "Negative"]) == "Positive / Negative (tie)",
    )
    check(
        "a tie can use translated words",
        page.describe_sentiment_leaders(
            ["Positive", "Negative"], "tie2", {"Positive": "P", "Negative": "N"}
        )
        == "P / N (tie2)",
    )
    emotions = [
        {"name": "Joy", "emoji": "J"},
        {"name": "Fear", "emoji": "F"},
    ]
    check("an emotion tie says (tie)", page.describe_emotion_leaders(emotions).endswith(" (tie)"))
    check("no emotion leader gives a dash", page.describe_emotion_leaders([]) == "—")
    check("no note when there are no entries", page.coverage_note(0, 0) is None)
    check("no note when all entries have an emotion", page.coverage_note(5, 5) is None)
    check(
        "note when no entry has an emotion",
        page.coverage_note(5, 0).startswith("No emotions have been detected yet."),
    )
    check("note counts the entries", "3 of your 5 entries" in page.coverage_note(5, 3))
    check(
        "a broken translated template falls back to English",
        "3 of your 5 entries" in page.coverage_note(5, 3, partial_text="{oops}"),
    )

    rhythm = [
        {"number": 1, "created_at": "2026-12-01T10:00:00", "text_preview": "a",
         "emotion_name": "Joy", "emotion_emoji": "J", "sentiment": "Positive", "compound_score": 0.5},
        {"number": 2, "created_at": "2026-12-02T10:00:00", "text_preview": "b",
         "emotion_name": None, "emotion_emoji": None, "sentiment": "Negative", "compound_score": -0.5},
    ]
    table = page.recent_entries_table(rhythm)
    check(
        "table columns are unchanged in English",
        list(table.columns) == ["#", "Date", "Text", "Emotion", "Sentiment", "Compound"],
    )
    check("newest entry comes first", list(table["#"]) == [2, 1])
    translated = page.recent_entries_table(
        rhythm, column_names={"date": "D2"}, sentiment_names={"Negative": "N2"}
    )
    check("column names can be translated", "D2" in translated.columns)
    check("sentiment values can be translated", "N2" in list(translated["Sentiment"]))

    # --- Translations ---
    source = (ROOT / "frontend" / "dashboard_page.py").read_text(encoding="utf-8")
    used = sorted(set(re.findall(r'\btrf?\(\s*"([a-z_]+)"', source)))
    english = load("en")
    translated_keys = [key for key in used if key in english]
    pending = [key for key in used if key not in english]
    check("27 dashboard texts are translated", len(translated_keys) >= 27)

    for code in LANGUAGES:
        texts = load(code)
        check(f"{code}: every translated dashboard text exists", all(key in texts for key in translated_keys))
        check(
            f"{code}: {{placeholders}} match English",
            all(placeholders(texts[key]) == placeholders(english[key]) for key in translated_keys if key in texts),
        )
        check(f"{code}: no empty texts", all(texts[key].strip() for key in translated_keys if key in texts))

    print(f"\nStill shown in English on the dashboard ({len(pending)} texts): {', '.join(pending)}")

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()