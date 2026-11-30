"""Languages and translated text for MoodMentor.

To add a language: create backend/app/locales/<code>.json with the same keys
as en.json, then add one line to SUPPORTED_LANGUAGES below. Nothing else
needs to change.
"""

import json
from pathlib import Path

LOCALES_DIR = Path(__file__).resolve().parent / "locales"
DEFAULT_LANGUAGE = "en"

# code -> the language's name written in its own script
SUPPORTED_LANGUAGES = {
    "en": "English",
    "hi": "हिन्दी",
    "te": "తెలుగు",
    "ta": "தமிழ்",
    "ml": "മലയാളം",
    "kn": "ಕನ್ನಡ",
    "mr": "मराठी",
}


def _load(code):
    path = LOCALES_DIR / f"{code}.json"
    with open(path, encoding="utf-8") as file:
        return json.load(file)


# Loaded once at startup. A missing or broken file fails loudly here.
_TRANSLATIONS = {code: _load(code) for code in SUPPORTED_LANGUAGES}


def is_supported(code):
    """True if this language code can be chosen."""
    return code in SUPPORTED_LANGUAGES


def get_translations(code):
    """All texts for a language. Any missing text falls back to English."""
    english = _TRANSLATIONS[DEFAULT_LANGUAGE]
    if code not in _TRANSLATIONS:
        return dict(english)
    return {**english, **_TRANSLATIONS[code]}


def translate(key, code=DEFAULT_LANGUAGE):
    """One text in one language. Unknown keys return the key itself."""
    return get_translations(code).get(key, key)