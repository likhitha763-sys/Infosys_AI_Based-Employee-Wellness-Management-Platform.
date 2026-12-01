"""Feasibility check: can MoodMentor read Indian-language text?

1. Translates sample sentences to English with IndicTrans2.
2. Runs the existing emotion model on the original text AND on the translation.

Nothing in the app is changed. Run from the project root:
    python backend/tests/try_indic_translation.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

try:
    from IndicTransToolkit.processor import IndicProcessor
except ImportError:
    from IndicTransToolkit import IndicProcessor

MODEL_NAME = "ai4bharat/indictrans2-indic-en-dist-200M"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

# (language code, sentence). Add your own rows to test more.
SAMPLES = [
    ("hin_Deva", "आज मैं बहुत उदास हूँ और किसी से बात करने का मन नहीं है।"),
    ("tel_Telu", "ఈ రోజు నాకు చాలా కోపంగా ఉంది, ఎవరూ నా మాట వినడం లేదు."),
    ("tam_Taml", "இன்று எனக்கு மிகவும் சோர்வாக இருக்கிறது, எதுவும் செய்ய மனம் வரவில்லை."),
    ("mal_Mlym", "ഇന്ന് എനിക്ക് വളരെ സന്തോഷം തോന്നുന്നു, പരീക്ഷയിൽ നല്ല മാർക്ക് കിട്ടി."),
    ("kan_Knda", "ನನಗೆ ಇಂದು ತುಂಬಾ ಚಿಂತೆಯಾಗಿದೆ, ನಾಳೆ ಪರೀಕ್ಷೆ ಇದೆ."),
    ("mar_Deva", "आज मला खूप एकटे वाटत आहे."),
]


def load_translator():
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME, trust_remote_code=True)
    model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_NAME, trust_remote_code=True)
    model.to(DEVICE).eval()
    return tokenizer, model, IndicProcessor(inference=True)


def translate(tokenizer, model, processor, text, source_language):
    batch = processor.preprocess_batch([text], src_lang=source_language, tgt_lang="eng_Latn")
    inputs = tokenizer(
        batch, truncation=True, padding="longest",
        return_tensors="pt", return_attention_mask=True,
    ).to(DEVICE)
    with torch.no_grad():
        generated = model.generate(
            **inputs, use_cache=True, min_length=0, max_length=256,
            num_beams=5, num_return_sequences=1,
        )
    decoded = tokenizer.batch_decode(
        generated, skip_special_tokens=True, clean_up_tokenization_spaces=True
    )
    return processor.postprocess_batch(decoded, lang="eng_Latn")[0]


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
    print(f"Loading {MODEL_NAME} on {DEVICE} (the first run downloads the model)...")
    tokenizer, model, processor = load_translator()

    for language, text in SAMPLES:
        english = translate(tokenizer, model, processor, text, language)
        print(f"\n[{language}] {text}")
        print(f"  English:                {english}")
        print(f"  Emotion, original text: {read_emotion(text)}")
        print(f"  Emotion, translated:    {read_emotion(english)}")


if __name__ == "__main__":
    main()