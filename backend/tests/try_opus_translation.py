"""Feasibility check 2: translate Indian-language text with opus-mt-mul-en.

Same idea as try_indic_translation.py but with a simpler model that works with
the transformers version already in this project. Nothing in the app changes.
Run from the project root:
    python backend/tests/try_opus_translation.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

MODEL_NAME = "Helsinki-NLP/opus-mt-mul-en"

# (language name, sentence). Add your own rows to test more.
SAMPLES = [
    ("Hindi", "आज मैं बहुत उदास हूँ और किसी से बात करने का मन नहीं है।"),
    ("Telugu", "ఈ రోజు నాకు చాలా కోపంగా ఉంది, ఎవరూ నా మాట వినడం లేదు."),
    ("Tamil", "இன்று எனக்கு மிகவும் சோர்வாக இருக்கிறது, எதுவும் செய்ய மனம் வரவில்லை."),
    ("Malayalam", "ഇന്ന് എനിക്ക് വളരെ സന്തോഷം തോന്നുന്നു, പരീക്ഷയിൽ നല്ല മാർക്ക് കിട്ടി."),
    ("Kannada", "ನನಗೆ ಇಂದು ತುಂಬಾ ಚಿಂತೆಯಾಗಿದೆ, ನಾಳೆ ಪರೀಕ್ಷೆ ಇದೆ."),
    ("Marathi", "आज मला खूप एकटे वाटत आहे."),
]


def translate(tokenizer, model, text):
    inputs = tokenizer([text], return_tensors="pt", padding=True, truncation=True, max_length=256)
    with torch.no_grad():
        generated = model.generate(**inputs, num_beams=4, max_new_tokens=128)
    return tokenizer.batch_decode(generated, skip_special_tokens=True)[0]


def read_emotion(text):
    """What the existing MoodMentor pipeline says about this text."""
    try:
        from backend.app.emotion import attach_emotions
        from backend.app.sentiment import analyze_text

        [result] = attach_emotions([analyze_text(text)])
        return f"{result.get('predicted_emotion')} (confidence {result.get('emotion_confidence')})"
    except Exception as exc:  # shown on screen on purpose, this is an experiment
        return f"could not analyze: {type(exc).__name__}: {exc}"


def main():
    print(f"Loading {MODEL_NAME} (the first run downloads a few hundred MB)...")
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_NAME).eval()

    for language, text in SAMPLES:
        english = translate(tokenizer, model, text)
        print(f"\n[{language}] {text}")
        print(f"  English:                {english}")
        print(f"  Emotion, original text: {read_emotion(text)}")
        print(f"  Emotion, translated:    {read_emotion(english)}")


if __name__ == "__main__":
    main()