"""Pytest check that every admin dashboard text exists in all seven languages.

    python -m pytest backend/tests/test_admin_translations.py -v
"""

import json
import re
from pathlib import Path

import pytest

LOCALES = Path(__file__).resolve().parents[1] / "app" / "locales"
OTHER_LANGUAGES = ["hi", "te", "ta", "ml", "kn", "mr"]


def load(code):
    return json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8-sig"))


def placeholders(text):
    return set(re.findall(r"\{(\w+)\}", text))


ENGLISH = {key: text for key, text in load("en").items() if key.startswith("admin_")}


def test_english_has_the_admin_texts():
    assert len(ENGLISH) >= 41


@pytest.mark.parametrize("code", OTHER_LANGUAGES)
def test_every_admin_text_exists(code):
    texts = load(code)
    assert [key for key in ENGLISH if key not in texts] == []


@pytest.mark.parametrize("code", OTHER_LANGUAGES)
def test_placeholders_match_english(code):
    texts = load(code)
    wrong = [
        key for key, english in ENGLISH.items()
        if key in texts and placeholders(texts[key]) != placeholders(english)
    ]
    assert wrong == []


@pytest.mark.parametrize("code", OTHER_LANGUAGES)
def test_no_admin_text_is_left_in_english(code):
    texts = load(code)
    untranslated = [key for key, english in ENGLISH.items() if texts.get(key) == english]
    assert untranslated == []