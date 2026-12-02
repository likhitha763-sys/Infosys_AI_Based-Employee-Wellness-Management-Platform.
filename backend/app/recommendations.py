"""Supportive wellness suggestions for detected emotions (no web code).

Input: the emotion scores from the emotion model, e.g. {"sadness": 0.82, "fear": 0.61}.
Output: suggestions in the user's language. Suggestions are general self-care
ideas. They are not medical advice and never a diagnosis.

Texts live in backend/app/locales/recs/<code>.json (same languages as i18n.py).
"""

import json
from pathlib import Path

from .i18n import DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES, is_supported

RECS_DIR = Path(__file__).resolve().parent / "locales" / "recs"

CONFIDENCE_THRESHOLD = 0.50  # an emotion counts when its score is at least this
MAX_RECOMMENDATIONS = 4  # most suggestions shown for one entry
TIPS_FOR_STRONGEST = 2  # tips from the strongest emotion's category
TIPS_FOR_OTHERS = 1  # tips from each further category

# Category -> tip ids, in the order they are shown.
TIPS = {
    "sadness": ["rec_sadness_1", "rec_sadness_2", "rec_sadness_3"],
    "anger": ["rec_anger_1", "rec_anger_2"],
    "fear": ["rec_fear_1", "rec_fear_2"],
    "confusion": ["rec_confusion_1", "rec_confusion_2"],
    "joy": ["rec_joy_1", "rec_joy_2"],
    "reflect": ["rec_reflect_1"],
}

# Category -> the emotion labels that use its tips. 'neutral' and
# 'no_clear_emotion' are left out on purpose: they give the neutral message.
_CATEGORY_EMOTIONS = {
    "sadness": ("sadness", "grief", "disappointment", "remorse", "guilt"),
    "anger": ("anger", "annoyance", "disgust"),
    "fear": ("fear", "nervousness", "embarrassment", "shame"),
    "confusion": ("confusion",),
    "joy": (
        "joy", "happiness", "excitement", "amusement", "pride", "optimism",
        "love", "admiration", "gratitude", "relief", "approval", "caring",
    ),
    "reflect": ("surprise", "curiosity", "realization", "desire"),
}
EMOTION_CATEGORY = {
    emotion: category
    for category, emotions in _CATEGORY_EMOTIONS.items()
    for emotion in emotions
}


def _load(code):
    with open(RECS_DIR / f"{code}.json", encoding="utf-8") as file:
        return json.load(file)


# Loaded once at startup. A missing or broken file fails loudly here.
_TEXTS = {code: _load(code) for code in SUPPORTED_LANGUAGES}


def text_for(key, language=DEFAULT_LANGUAGE):
    """One text in one language, falling back to English, then to the key."""
    code = language if is_supported(language or "") else DEFAULT_LANGUAGE
    return _TEXTS[code].get(key) or _TEXTS[DEFAULT_LANGUAGE].get(key, key)


def _detected_emotions(scores):
    """Emotions at or above the threshold that have suggestions, strongest first."""
    detected = []
    for name, score in (scores or {}).items():
        try:
            value = float(score)
        except (TypeError, ValueError):
            continue
        label = str(name).strip().lower()
        if value >= CONFIDENCE_THRESHOLD and label in EMOTION_CATEGORY:
            detected.append((label, value))
    detected.sort(key=lambda item: -item[1])
    return detected


def recommend(scores, language=DEFAULT_LANGUAGE):
    """Suggestions for the given emotion scores, in the given language."""
    recommendations = []
    used_categories = []
    seen_ids = set()

    for emotion, confidence in _detected_emotions(scores):
        category = EMOTION_CATEGORY[emotion]
        if category in used_categories:
            continue  # related emotions share one set of tips
        used_categories.append(category)
        allowed = TIPS_FOR_STRONGEST if len(used_categories) == 1 else TIPS_FOR_OTHERS

        for tip_id in TIPS[category][:allowed]:
            if len(recommendations) >= MAX_RECOMMENDATIONS:
                break
            if tip_id in seen_ids:
                continue
            seen_ids.add(tip_id)
            recommendations.append(
                {
                    "id": tip_id,
                    "category": category,
                    "emotion": emotion,
                    "confidence": round(confidence, 4),
                    "text": text_for(tip_id, language),
                }
            )

    return {
        "recommendations": recommendations,
        "message": None if recommendations else text_for("neutral_message", language),
        "threshold": CONFIDENCE_THRESHOLD,
    }