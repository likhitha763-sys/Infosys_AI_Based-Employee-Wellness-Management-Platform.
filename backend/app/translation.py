"""Translate Indian-language journal text to English for emotion analysis.

The emotion model and VADER only understand English, so text written in Hindi,
Marathi, Telugu, Tamil, Malayalam or Kannada is translated first. The model runs
on this computer: the text is never sent to an outside service.

This module contains no web code. FastAPI (main.py) calls prepare_text().
Text is never written to the log.
"""

import logging
import os
import re
import threading
import unicodedata
from pathlib import Path
from typing import NamedTuple

from dotenv import load_dotenv

# Read settings from backend/.env if the file exists.
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

logger = logging.getLogger("moodmentor")

DEFAULT_LANGUAGE = "en"
DEFAULT_MODEL_NAME = "Helsinki-NLP/opus-mt-mul-en"

# (first code point, last code point, language code) for each supported script.
SCRIPT_RANGES = (
    (0x0900, 0x097F, "hi"),  # Devanagari: Hindi, or Marathi (see detect_language)
    (0x0B80, 0x0BFF, "ta"),  # Tamil
    (0x0C00, 0x0C7F, "te"),  # Telugu
    (0x0C80, 0x0CFF, "kn"),  # Kannada
    (0x0D00, 0x0D7F, "ml"),  # Malayalam
)
LATIN_LIMIT = 0x0250  # letters below this code point count as Latin (English)
INDIC_SHARE_TO_TRANSLATE = 0.20  # share of letters in an Indian script that triggers translation
OTHER_SHARE_UNSUPPORTED = 0.50  # share of letters in an unsupported script
MAX_SENTENCES = 20  # longer entries are translated only up to this point
MAX_TOKENS_PER_SENTENCE = 256


class TranslationError(RuntimeError):
    """The text could not be translated."""


class TranslationUnavailableError(TranslationError):
    """Translation is switched off, or the translation model could not be loaded."""


class UnsupportedTextError(ValueError):
    """The text is written in a language MoodMentor cannot read yet."""


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


def is_enabled():
    """True unless TRANSLATION_ENABLED is set to false/0/no/off in backend/.env."""
    value = os.getenv("TRANSLATION_ENABLED", "true").strip().lower()
    return value not in ("false", "0", "no", "off")


def get_model_name():
    """The Hugging Face translation model (can be changed in backend/.env)."""
    return os.getenv("TRANSLATION_MODEL_NAME", DEFAULT_MODEL_NAME)


# ---------------------------------------------------------------------------
# Detecting the language (no model needed)
# ---------------------------------------------------------------------------


def _count_letters(text):
    """Count letters per Indian script, plus Latin and other-script letters."""
    indic = {}
    latin = 0
    other = 0
    for char in text:
        category = unicodedata.category(char)[0]
        if category not in ("L", "M"):
            continue
        code = ord(char)
        for low, high, language in SCRIPT_RANGES:
            if low <= code <= high:
                indic[language] = indic.get(language, 0) + 1
                break
        else:
            if category == "M":
                continue  # a stray combining mark outside the supported scripts
            if code < LATIN_LIMIT:
                latin += 1
            else:
                other += 1
    return indic, latin, other


def detect_language(text, preferred_language=None):
    """Guess the language from the writing system.

    Returns "en" (English, or anything written in Latin letters), "hi", "mr",
    "te", "ta", "ml", "kn", or "other" for an unsupported script. Hindi and
    Marathi share one script, so the user's chosen language decides between them.
    """
    indic, latin, other = _count_letters(text)
    indic_total = sum(indic.values())
    total = indic_total + latin + other
    if total == 0:
        return DEFAULT_LANGUAGE
    if indic_total / total >= INDIC_SHARE_TO_TRANSLATE:
        language = max(indic, key=indic.get)
        if language == "hi" and preferred_language == "mr":
            language = "mr"
        return language
    if other / total >= OTHER_SHARE_UNSUPPORTED:
        return "other"
    return DEFAULT_LANGUAGE


_SENTENCE_END = re.compile(r"(?<=[.!?\u0964\u0965])\s+|\n+")


def split_sentences(text):
    """Split text into sentences (also at the Hindi danda and at line breaks)."""
    return [piece.strip() for piece in _SENTENCE_END.split(text) if piece and piece.strip()]


# ---------------------------------------------------------------------------
# The translation engine (loaded once, on first use)
# ---------------------------------------------------------------------------


class OpusEngine:
    """Helsinki-NLP opus-mt-mul-en: many languages to English, no language tag needed."""

    def __init__(self):
        self._lock = threading.Lock()
        self._bundle = None

    def _load(self):
        with self._lock:
            if self._bundle is None:
                try:
                    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

                    name = get_model_name()
                    tokenizer = AutoTokenizer.from_pretrained(name)
                    model = AutoModelForSeq2SeqLM.from_pretrained(name).eval()
                except Exception as exc:
                    raise TranslationUnavailableError(
                        "The translation model could not be loaded. The first use needs "
                        "an internet connection to download it. Please try again, "
                        "or write in English."
                    ) from exc
                self._bundle = (tokenizer, model)
            return self._bundle

    def translate(self, sentences, source_language):
        """Translate a list of sentences. Returns one English string per sentence."""
        import torch

        tokenizer, model = self._load()
        inputs = tokenizer(
            sentences,
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=MAX_TOKENS_PER_SENTENCE,
        )
        with torch.no_grad():
            generated = model.generate(**inputs, num_beams=4, max_new_tokens=128)
        return tokenizer.batch_decode(generated, skip_special_tokens=True)


_engine = None
_engine_lock = threading.Lock()


def get_engine():
    """The engine in use (created on first call)."""
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = OpusEngine()
        return _engine


def set_engine(engine):
    """Replace the engine (used by tests). Pass None to go back to the default."""
    global _engine
    with _engine_lock:
        _engine = engine


# ---------------------------------------------------------------------------
# Public function
# ---------------------------------------------------------------------------


class Prepared(NamedTuple):
    english_text: str  # what the emotion model and VADER will read
    source_language: str  # language the user wrote in
    translated: bool  # False when the text was already English
    truncated: bool  # True when only the first MAX_SENTENCES were translated


def prepare_text(text, preferred_language=None):
    """Return the English text to analyze.

    Raises UnsupportedTextError, TranslationUnavailableError or TranslationError.
    """
    language = detect_language(text, preferred_language)
    if language == DEFAULT_LANGUAGE:
        return Prepared(text, DEFAULT_LANGUAGE, False, False)
    if language == "other":
        raise UnsupportedTextError(
            "This language is not supported yet. Please write in English, Hindi, "
            "Marathi, Telugu, Tamil, Malayalam or Kannada."
        )
    if not is_enabled():
        raise TranslationUnavailableError(
            "Translation is switched off, so only English text can be analyzed right now."
        )

    sentences = split_sentences(text)
    truncated = len(sentences) > MAX_SENTENCES
    sentences = sentences[:MAX_SENTENCES]

    try:
        pieces = get_engine().translate(sentences, language)
    except TranslationError:
        raise
    except Exception as exc:
        logger.error("Translation failed: %s", type(exc).__name__)
        raise TranslationError("The text could not be translated. Please try again.") from exc

    english = " ".join(piece.strip() for piece in pieces if piece and piece.strip())
    if not english:
        raise TranslationError("The text could not be translated. Please try again.")
    return Prepared(english, language, True, truncated)

def warm_up():
    """Load the translation model ahead of the first request. Never raises an error."""
    if not is_enabled():
        return
    try:
        engine = get_engine()
        if hasattr(engine, "_load"):
            engine._load()
        logger.info("Translation model is ready.")
    except Exception as exc:
        logger.warning("Translation model could not be loaded yet: %s", type(exc).__name__)