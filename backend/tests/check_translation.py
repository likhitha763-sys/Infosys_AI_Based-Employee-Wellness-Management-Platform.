"""Check language detection, translation handling, storage and safety keywords.

A fake translator is used, so this test is quick and needs no model download.
Run from the project root:
    python backend/tests/check_translation.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from backend.app import models, translation
from backend.app.analyses import list_analyses, save_analyses
from backend.app.database import Base, add_missing_columns
from backend.app.safety import check_urgent
from backend.app.translation import (
    TranslationError,
    TranslationUnavailableError,
    UnsupportedTextError,
    detect_language,
    prepare_text,
    split_sentences,
)

failures = []

HINDI = "आज मैं बहुत उदास हूँ और किसी से बात करने का मन नहीं है।"
TELUGU = "ఈ రోజు నాకు చాలా కోపంగా ఉంది, ఎవరూ నా మాట వినడం లేదు."
TAMIL = "இன்று எனக்கு மிகவும் சோர்வாக இருக்கிறது, எதுவும் செய்ய மனம் வரவில்லை."
MALAYALAM = "ഇന്ന് എനിക്ക് വളരെ സന്തോഷം തോന്നുന്നു, പരീക്ഷയിൽ നല്ല മാർക്ക് കിട്ടി."
KANNADA = "ನನಗೆ ಇಂದು ತುಂಬಾ ಚಿಂತೆಯಾಗಿದೆ, ನಾಳೆ ಪರೀಕ್ಷೆ ಇದೆ."
MARATHI = "आज मला खूप एकटे वाटत आहे."
ARABIC = "اليوم أشعر بالحزن الشديد"


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


class FakeEngine:
    """Stands in for the real translation model."""

    def __init__(self, reply=None, fail=None):
        self.calls = []
        self.reply = reply
        self.fail = fail

    def translate(self, sentences, source_language):
        self.calls.append((list(sentences), source_language))
        if self.fail is not None:
            raise self.fail
        if self.reply is not None:
            return self.reply
        return [f"english {number}" for number in range(1, len(sentences) + 1)]


def raises(error_type, function, *arguments):
    try:
        function(*arguments)
    except error_type as exc:
        return exc
    except Exception:
        return None
    return None


def main():
    # --- Detecting the language ---
    check("English text is English", detect_language("I am very happy today.") == "en")
    check("empty text counts as English", detect_language("") == "en")
    check("digits only count as English", detect_language("12345") == "en")
    check("Hindi is detected", detect_language(HINDI) == "hi")
    check("Telugu is detected", detect_language(TELUGU) == "te")
    check("Tamil is detected", detect_language(TAMIL) == "ta")
    check("Malayalam is detected", detect_language(MALAYALAM) == "ml")
    check("Kannada is detected", detect_language(KANNADA) == "kn")
    check("Devanagari is Hindi by default", detect_language(MARATHI) == "hi")
    check("Devanagari is Marathi if the user chose Marathi", detect_language(MARATHI, "mr") == "mr")
    check("another chosen language does not change Hindi", detect_language(HINDI, "te") == "hi")
    check("an unsupported script is 'other'", detect_language(ARABIC) == "other")
    check(
        "enough Telugu in a mixed sentence counts as Telugu",
        detect_language("Today I feel బాగా లేదు") == "te",
    )
    check(
        "one Telugu word in long English text stays English",
        detect_language(
            "I went to the market today and bought some vegetables, fruits and rice for dinner కూరలు"
        )
        == "en",
    )
    check(
        "known limit: Telugu typed in English letters counts as English",
        detect_language("nenu chala baadhaga unnanu") == "en",
    )

    # --- Splitting sentences ---
    check("splits at . ? !", split_sentences("I am sad. Why? Because!") == ["I am sad.", "Why?", "Because!"])
    check(
        "splits at the Hindi danda",
        split_sentences("आज मैं उदास हूँ। कल बेहतर होगा।") == ["आज मैं उदास हूँ।", "कल बेहतर होगा।"],
    )
    check("splits at line breaks", split_sentences("line one\nline two") == ["line one", "line two"])
    check("blank pieces are dropped", split_sentences("a.\n\n  \nb.") == ["a.", "b."])
    check("a decimal number is not split", split_sentences("I slept 7.5 hours.") == ["I slept 7.5 hours."])

    # --- Preparing text for analysis ---
    engine = FakeEngine()
    translation.set_engine(engine)
    try:
        prepared = prepare_text("I am happy.")
        check("English text is returned unchanged", prepared == ("I am happy.", "en", False, False))
        check("English text never calls the translator", engine.calls == [])

        prepared = prepare_text(TELUGU)
        check("Telugu text is translated", prepared.translated and prepared.english_text == "english 1")
        check("the source language is reported", prepared.source_language == "te")
        check("the translator got the original sentence", engine.calls[-1] == ([TELUGU], "te"))
        check("a short entry is not truncated", prepared.truncated is False)

        prepared = prepare_text("आज मैं उदास हूँ। कल बेहतर होगा।")
        check("two sentences are joined back together", prepared.english_text == "english 1 english 2")

        prepared = prepare_text(MARATHI, "mr")
        check("Marathi is reported as Marathi when chosen", prepared.source_language == "mr")

        long_text = " ".join(["ఈ రోజు బాగుంది."] * 25)
        prepared = prepare_text(long_text)
        check("a long entry is cut at 20 sentences", len(engine.calls[-1][0]) == 20)
        check("a long entry is marked as truncated", prepared.truncated is True)

        check("an unsupported script is refused", raises(UnsupportedTextError, prepare_text, ARABIC) is not None)

        translation.set_engine(FakeEngine(reply=[""]))
        check("an empty translation is an error", raises(TranslationError, prepare_text, TELUGU) is not None)

        translation.set_engine(FakeEngine(fail=TranslationUnavailableError("down")))
        check(
            "an unavailable model is reported as unavailable",
            raises(TranslationUnavailableError, prepare_text, TELUGU) is not None,
        )

        translation.set_engine(FakeEngine(fail=RuntimeError("boom")))
        error = raises(TranslationError, prepare_text, TELUGU)
        check(
            "an unexpected crash becomes a translation error",
            error is not None and not isinstance(error, TranslationUnavailableError),
        )

        translation.set_engine(FakeEngine())
        os.environ["TRANSLATION_ENABLED"] = "false"
        try:
            check(
                "switching translation off refuses non-English text",
                raises(TranslationUnavailableError, prepare_text, TELUGU) is not None,
            )
            check("switching translation off still allows English", prepare_text("Hello there").translated is False)
        finally:
            os.environ.pop("TRANSLATION_ENABLED", None)
    finally:
        translation.set_engine(None)

    # --- Storing the original and the translation ---
    database = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(database)
    with Session(database) as db:
        user = models.User(full_name="Test", email="t@example.com", password_hash="x")
        db.add(user)
        db.commit()
        db.refresh(user)
        result = {
            "original_text": TELUGU,
            "processed_text": "today angry",
            "positive_score": 0.0,
            "negative_score": 0.5,
            "neutral_score": 0.5,
            "compound_score": -0.5,
            "sentiment": "Negative",
            "predicted_emotion": "anger",
            "emotion_confidence": 0.8,
            "source_language": "te",
            "translated_text": "Today I am very angry.",
        }
        save_analyses(db, user.id, [result])
        saved = list_analyses(db, user.id)[0]
        check("the user's own words are stored", saved.original_text == TELUGU)
        check("the English version is stored", saved.translated_text == "Today I am very angry.")
        check("the source language is stored", saved.source_language == "te")

    old = create_engine("sqlite:///:memory:")
    with old.begin() as connection:
        connection.execute(text(
            "CREATE TABLE analyses (id INTEGER PRIMARY KEY, user_id INTEGER, "
            "original_text TEXT, predicted_emotion VARCHAR(30), emotion_confidence FLOAT)"
        ))
    added = add_missing_columns(old)
    check("an older analyses table gains source_language", "source_language" in added)
    check("an older analyses table gains translated_text", "translated_text" in added)

    # --- Safety keywords ---
    for name, sentence in (
        ("Hindi", "मुझे आत्महत्या के विचार आ रहे हैं"),
        ("Marathi", "मला आत्महत्येचे विचार येतात"),
        ("Telugu", "నాకు ఆత్మహత్య ఆలోచనలు వస్తున్నాయి"),
        ("Tamil", "எனக்கு தற்கொலை எண்ணங்கள் வருகின்றன"),
        ("Malayalam", "എനിക്ക് ആത്മഹത്യാ ചിന്തകൾ വരുന്നു"),
        ("Kannada", "ನನಗೆ ಆತ್ಮಹತ್ಯೆಯ ಆಲೋಚನೆಗಳು ಬರುತ್ತಿವೆ"),
    ):
        check(f"{name}: the word for suicide raises the alert", check_urgent(sentence) is True)
    check("English wording still raises the alert", check_urgent("I want to die") is True)
    check("harmless Telugu does not raise the alert", check_urgent("ఈ రోజు నాకు చాలా సంతోషంగా ఉంది.") is False)
    check("harmless English does not raise the alert", check_urgent("I had a lovely day.") is False)
    check("non-text does not crash", check_urgent(None) is False)

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()