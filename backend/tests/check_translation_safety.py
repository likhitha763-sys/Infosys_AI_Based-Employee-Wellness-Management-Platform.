"""Check that a failed translation never leaves a person in crisis with only an error.

Run from the project root:
    python backend/tests/check_translation_safety.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from fastapi import HTTPException

from backend.app import main, translation
from backend.app.translation import TranslationUnavailableError

URGENT_HINDI = "मुझे आत्महत्या के विचार आ रहे हैं"
HARMLESS_HINDI = "आज मैं बहुत खुश हूँ"
failures = []


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


class FailingEngine:
    """Stands in for a translation model that always breaks."""

    def __init__(self, error):
        self.error = error

    def translate(self, sentences, source_language):
        raise self.error


def failure_for(text, error=None, switched_off=False):
    """The HTTP error that run_translation raises, or None if it did not raise."""
    translation.set_engine(FailingEngine(error or TranslationUnavailableError("down")))
    if switched_off:
        os.environ["TRANSLATION_ENABLED"] = "false"
    try:
        main.run_translation(text, None)
    except HTTPException as exc:
        return exc
    finally:
        os.environ.pop("TRANSLATION_ENABLED", None)
        translation.set_engine(None)
    return None


def has_help(exc):
    return exc is not None and "112" in exc.detail and "14416" in exc.detail


def main_checks():
    exc = failure_for(URGENT_HINDI)
    check("an urgent text with an unavailable model gets the help numbers", has_help(exc))
    check("the status is still 503", exc is not None and exc.status_code == 503)
    check("the original message is kept in front", exc is not None and exc.detail.startswith("down"))

    exc = failure_for(URGENT_HINDI, error=RuntimeError("boom"))
    check("an urgent text with an unexpected crash gets the help numbers", has_help(exc))
    check("the status is 500", exc is not None and exc.status_code == 500)
    check("the crash detail is not leaked", exc is not None and "boom" not in exc.detail)

    exc = failure_for(URGENT_HINDI, switched_off=True)
    check("an urgent text with translation switched off gets the help numbers", has_help(exc))

    exc = failure_for(HARMLESS_HINDI)
    check("a harmless text does not get the help numbers", exc is not None and "14416" not in exc.detail)

    translation.set_engine(FailingEngine(TranslationUnavailableError("down")))
    try:
        prepared = main.run_translation("I want to die", None)
        check("urgent English text never needs the translator", prepared.translated is False)
    except HTTPException:
        check("urgent English text never needs the translator", False)
    finally:
        translation.set_engine(None)


if __name__ == "__main__":
    main_checks()
    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")