"""Check the translated report sentences and emotion panels.

English wording must stay exactly as before; every other language must have all texts.
Run from the project root:
    python frontend/tests/check_report_translation.py
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "frontend"))

import analysis_page as page  # noqa: E402

LANGUAGES = ("en", "hi", "te", "ta", "ml", "kn", "mr")
KEYS = [
    "rep_neutral_main", "rep_neutral_edge", "rep_lean_strongly_positive", "rep_lean_strongly_negative",
    "rep_lean_moderately_positive", "rep_lean_moderately_negative", "rep_lean_mildly_positive",
    "rep_lean_mildly_negative", "rep_weak", "rep_mixed", "rep_empty", "rp_compound_caption",
    "rp_emotion_caption", "rp_confidence_help", "rp_expl_none", "rp_expl_unclear", "rp_expl_neutral",
    "rp_expl_guess", "rp_top_scores", "rp_engine_finetuned", "rp_engine_pretrained", "cmp_title",
    "cmp_vader_title", "cmp_vader_line", "cmp_vader_note", "cmp_model_title", "cmp_found", "cmp_none",
    "cmp_guess", "cmp_top3",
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


def entry(label, compound, pos=0.0, neg=0.0, processed="word"):
    return {"sentiment": label, "compound_score": compound, "positive_score": pos,
            "negative_score": neg, "processed_text": processed}


def stub(key, default, **values):
    return f"<{key}{sorted(values.items()) if values else ''}>"


def main():
    en = load("en")

    # --- English output equals the English locale text (so nothing changed for English users) ---
    for level, strength in (("strongly", 0.7), ("moderately", 0.4), ("mildly", 0.1)):
        for label in ("Positive", "Negative"):
            sign = 1 if label == "Positive" else -1
            lines = page.build_report(entry(label, sign * strength))
            expected = [en[f"rep_lean_{level}_{label.lower()}"]]
            if level == "mildly":
                expected.append(en["rep_weak"])
            check(f"English report: {level} {label.lower()}", lines == expected)
    check("English report: neutral", page.build_report(entry("Neutral", 0.0)) == [en["rep_neutral_main"]])
    check("English report: neutral near the edge", page.build_report(entry("Neutral", 0.04)) == [en["rep_neutral_main"], en["rep_neutral_edge"]])
    check("English report: mixed feelings", page.build_report(entry("Positive", 0.7, 0.3, 0.2)) == [en["rep_lean_strongly_positive"], en["rep_mixed"]])
    check("English report: empty text", page.build_report(entry("Positive", 0.7, processed="")) == [en["rep_lean_strongly_positive"], en["rep_empty"]])

    check("English: no emotion saved", page.emotion_explanation({"predicted_emotion": None}) == en["rp_expl_none"])
    check("English: a backend note wins", page.emotion_explanation({"predicted_emotion": None, "emotion_note": "N"}) == "N")
    check("English: no clear emotion", page.emotion_explanation({"predicted_emotion": "no_clear_emotion"}) == en["rp_expl_unclear"])
    check("English: neutral", page.emotion_explanation({"predicted_emotion": "neutral"}) == en["rp_expl_neutral"])
    guess = {"predicted_emotion": "sadness", "emotion_name": "Sadness"}
    check("English: best guess", page.emotion_explanation(guess) == en["rp_expl_guess"].format(name="Sadness"))
    check("a translated emotion name is used", page.emotion_explanation(guess, None, {"emo_sadness": "SAD2"}) == en["rp_expl_guess"].format(name="SAD2"))

    top = {"top_emotions": [{"emotion": "sadness", "score": 0.9}, {"emotion": "fear", "score": 0.6}]}
    check("English: top scores", page.top_emotions_text(top) == en["rp_top_scores"].format(scores="sadness 0.90, fear 0.60"))
    check("top scores use translated names", page.top_emotions_text(top, lambda k, d, **v: v["scores"], {"emo_sadness": "SAD2"}) == "SAD2 0.90, fear 0.60")
    check("no top scores gives nothing", page.top_emotions_text({}) is None)
    check("English: fine-tuned engine", page.engine_text({"emotion_engine": "finetuned"}) == en["rp_engine_finetuned"])
    check("English: pretrained engine", page.engine_text({"emotion_engine": "pretrained"}) == en["rp_engine_pretrained"])
    check("an unknown engine gives nothing", page.engine_text({}) is None)

    # --- The right keys are asked for ---
    check("keys: weak positive", page.build_report(entry("Positive", 0.1), stub) == ["<rep_lean_mildly_positive>", "<rep_weak>"])
    check("keys: strong negative", page.build_report(entry("Negative", -0.9), stub) == ["<rep_lean_strongly_negative>"])
    check("keys: neutral", page.build_report(entry("Neutral", 0.0), stub) == ["<rep_neutral_main>"])

    # --- Readable labels ---
    check("a label in English is plain words", page.readable_label("no_clear_emotion") == "no clear emotion")
    check("joy is shown as happiness when translated", page.readable_label("joy", {"emo_happiness": "H2"}) == "H2")
    check("another label is translated", page.readable_label("sadness", {"emo_sadness": "S2"}) == "S2")
    check("an unknown label stays readable", page.readable_label("wonder", {"emo_sadness": "S2"}) == "wonder")

    # --- Every language has every text ---
    source = (ROOT / "frontend" / "analysis_page.py").read_text(encoding="utf-8")
    used = set(re.findall(r'\bscreen\(\s*"([a-z0-9_]+)"', source))
    for code in LANGUAGES:
        texts = load(code)
        check(f"{code}: every new text exists", all(key in texts for key in KEYS))
        check(f"{code}: every text the page asks for exists", all(key in texts for key in used))
        check(f"{code}: no empty texts", all(texts[key].strip() for key in KEYS if key in texts))
        check(f"{code}: {{placeholders}} match English", all(placeholders(texts[key]) == placeholders(en[key]) for key in KEYS if key in texts))
        check(f"{code}: bold markers are kept", all(texts[key].count("**") == en[key].count("**") for key in KEYS if key in texts))

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()