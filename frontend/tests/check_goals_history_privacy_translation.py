"""Check the translated Goals, History and Privacy pages.

Run from the project root:
    python frontend/tests/check_goals_history_privacy_translation.py
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "frontend"))

import analysis_page as page  # noqa: E402

LANGUAGES = ("en", "hi", "te", "ta", "ml", "kn", "mr")
EXPECTED = [
    "gl_intro", "gl_new_label", "gl_new_placeholder", "gl_target_label", "gl_btn_add",
    "gl_warn_empty", "gl_added", "gl_none", "gl_progress", "gl_done", "gl_btn_delete",
    "gl_del_all_title", "gl_btn_del_all", "gl_confirm",
    "hi_title", "hi_refresh", "hi_none", "hi_prev", "hi_next", "hi_page", "hi_select",
    "pv_title", "pv_intro", "pv_dl_title", "pv_btn_prepare", "pv_btn_download",
    "pv_del_title", "pv_del_caption", "pv_btn_delete", "pv_deleted",
]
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
    english = load("en")

    # --- The page asks for these texts ---
    source = (ROOT / "frontend" / "analysis_page.py").read_text(encoding="utf-8")
    used = set(re.findall(r'\bscreen\(\s*"((?:gl|hi|pv)_[a-z_]+)"', source))
    check("the pages ask for all 30 new texts", not (set(EXPECTED) - used))
    check("every text the pages ask for is known", used <= set(EXPECTED))

    # --- Every language has them, with matching {placeholders} ---
    for code in LANGUAGES:
        texts = load(code)
        check(f"{code}: all 30 texts exist", all(key in texts for key in EXPECTED))
        check(f"{code}: none are empty", all(texts[key].strip() for key in EXPECTED if key in texts))
        check(
            f"{code}: {{placeholders}} match English",
            all(
                placeholders(texts[key]) == placeholders(english[key])
                for key in EXPECTED if key in texts
            ),
        )
    check("progress keeps {done} and {total}", placeholders(english["gl_progress"]) == {"done", "total"})
    check("page label keeps {page}, {last} and {total}", placeholders(english["hi_page"]) == {"page", "last", "total"})

    # --- The history table ---
    items = [
        {"created_at": "2026-12-01T10:00:00", "original_text": "I feel fine", "emotion_name": "Happiness",
         "emotion_emoji": "J", "sentiment": "Positive", "compound_score": 0.5},
        {"created_at": "2026-12-02T10:00:00", "original_text": "bad day", "emotion_name": None,
         "emotion_emoji": None, "sentiment": "Negative", "compound_score": -0.5},
    ]
    table = page.history_table(items)
    check("English columns are unchanged", list(table.columns) == ["Date", "Text", "Emotion", "Sentiment", "Compound"])
    check("English emotion text is unchanged", list(table["Emotion"]) == ["J Happiness", "Not analyzed"])
    check("English sentiment is unchanged", list(table["Sentiment"]) == ["Positive", "Negative"])

    labels = {"emo_happiness": "HAPPY2", "sent_positive": "POS2", "sent_negative": "NEG2", "ch_not_analyzed": "NA2"}
    names = {"date": "D2", "text": "T2", "emotion": "E2", "sentiment": "S2", "compound": "C2"}
    table = page.history_table(items, labels, names)
    check("columns can be translated", list(table.columns) == ["D2", "T2", "E2", "S2", "C2"])
    check("emotion names can be translated", list(table["E2"]) == ["J HAPPY2", "NA2"])
    check("sentiment values can be translated", list(table["S2"]) == ["POS2", "NEG2"])

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()