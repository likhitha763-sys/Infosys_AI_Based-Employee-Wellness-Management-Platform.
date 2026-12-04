"""Check the translated check-in page (consent, crisis message, errors, emotion names).

Run from the project root:
    python frontend/tests/check_checkin_translation.py
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "frontend"))

import analysis_page as page  # noqa: E402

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
    english = load("en")

    # --- English wording is unchanged ---
    check("the crisis message matches the code", english["ci_safety_message"] == page.SAFETY_MESSAGE)
    check("'empty text' matches the code", english["ci_err_empty"] == page.validate_text(""))
    too_long = page.validate_text("x" * (page.MAX_TEXT_LENGTH + 1))
    check(
        "'too long' matches the code",
        english["ci_err_too_long"].format(limit=f"{page.MAX_TEXT_LENGTH:,}") == too_long,
    )
    check("emotion text in English", page.emotion_text({"emotion_name": "Happiness", "emotion_emoji": "J"}) == "J Happiness")
    check("'not analyzed' in English", page.emotion_text({}) == "Not analyzed")

    # --- Translated helpers (a stand-in replaces the translator) ---
    real_screen = page.screen
    page.screen = lambda key, default, **values: f"<{key}|{sorted(values.items())}>"
    try:
        check("an empty-text error is translated", page.localized_error(page.validate_text("")) == "<ci_err_empty|[]>")
        check(
            "a too-long error is translated and keeps the limit",
            page.localized_error(too_long) == "<ci_err_too_long|[('limit', '10,000')]>",
        )
        check("any other message is left as it is", page.localized_error("Something else") == "Something else")
        check("the crisis message is translated", page.safety_message() == "<ci_safety_message|[]>")
    finally:
        page.screen = real_screen

    labels = {"emo_happiness": "HAPPY2", "ch_not_analyzed": "NA2"}
    check(
        "an emotion name is translated",
        page.emotion_text({"emotion_name": "Happiness", "emotion_emoji": "J"}, labels) == "J HAPPY2",
    )
    check("'not analyzed' is translated", page.emotion_text({}, labels) == "NA2")

    # --- Every text the page asks for exists in all seven languages ---
    source = (ROOT / "frontend" / "analysis_page.py").read_text(encoding="utf-8")
    used = sorted(set(re.findall(r'\bscreen\(\s*"([a-z0-9_]+)"', source)))
    check("the page asks for translated texts", len(used) >= 28)
    for code in LANGUAGES:
        texts = load(code)
        missing = [key for key in used if key not in texts]
        check(f"{code}: every text the page asks for exists", not missing)
        check(
            f"{code}: {{placeholders}} match English",
            all(placeholders(texts[key]) == placeholders(english[key]) for key in used if key in texts and key in english),
        )
        check(f"{code}: the title is quoted in the consent hint", texts["ci_consent_title"] in texts["ci_consent_info"])

    # --- The crisis message must keep its numbers in every language ---
    for code in LANGUAGES:
        message = load(code)["ci_safety_message"]
        check(f"{code}: the crisis message keeps 112", "112" in message)
        check(f"{code}: the crisis message keeps 14416", "**14416**" in message)
        check(f"{code}: the crisis message keeps 1-800-891-4416", "1-800-891-4416" in message)

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()