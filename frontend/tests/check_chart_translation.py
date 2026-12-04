"""Check translated chart texts and emotion names.

Run from the project root:
    python frontend/tests/check_chart_translation.py
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "frontend"))

import charts  # noqa: E402
from backend.app.emotion import EMOTION_DISPLAY  # noqa: E402

LANGUAGES = ("en", "hi", "te", "ta", "ml", "kn", "mr")
failures = []


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


def load(code):
    path = ROOT / "backend" / "app" / "locales" / f"{code}.json"
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    rhythm = [
        {"number": 1, "created_at": "2026-12-01T10:00:00", "compound_score": 0.5,
         "sentiment": "Positive", "text_preview": "a", "emotion_name": "Happiness", "emotion_emoji": "J"},
        {"number": 2, "created_at": "2026-12-02T10:00:00", "compound_score": -0.5,
         "sentiment": "Negative", "text_preview": "b", "emotion_name": None, "emotion_emoji": None},
    ]
    counts = [
        {"emotion": "joy", "name": "Happiness", "emoji": "J", "count": 3, "percent": 75.0, "is_emotion": True},
        {"emotion": "sadness", "name": "Sadness", "emoji": "S", "count": 1, "percent": 25.0, "is_emotion": True},
    ]
    sentiments = [
        {"sentiment": "Positive", "count": 2, "percent": 50.0},
        {"sentiment": "Negative", "count": 2, "percent": 50.0},
    ]
    labels = {
        "ch_y_compound": "Y2", "ch_x_entry_number": "X2", "ch_entry": "ENTRY2",
        "ch_compound_score": "COMP2", "ch_entries": "ENTRIES2", "ch_entries_lower": "entries2",
        "ch_sentiment": "SENT2", "ch_neutral_line": "NEUTRAL2", "ch_not_analyzed": "NA2",
        "emo_happiness": "HAPPY2", "emo_sadness": "SAD2",
        "sent_positive": "POS2", "sent_negative": "NEG2",
    }

    # --- English is the default ---
    check("emotion label in English", charts.emotion_label("Happiness", "J") == "J Happiness")
    check("'not analyzed' in English", charts.emotion_label(None, None) == "Not analyzed")
    figure = charts.build_rhythm_figure(rhythm)
    check("rhythm y axis in English", figure.layout.yaxis.title.text == "Compound sentiment score")
    check("rhythm x axis in English", figure.layout.xaxis.title.text == "Entry number")
    check("rhythm hover in English", "Compound score" in figure.data[0].hovertemplate)
    check("sentiment bar axis in English", charts.build_sentiment_bar(sentiments).layout.yaxis.title.text == "Entries")

    # --- Translated ---
    check("emotion label translated", charts.emotion_label("Happiness", "J", labels) == "J HAPPY2")
    check("an unknown emotion stays as it is", charts.emotion_label("Wonder", "W", labels) == "W Wonder")
    check("'not analyzed' translated", charts.emotion_label(None, None, labels) == "NA2")
    figure = charts.build_rhythm_figure(rhythm, labels)
    check("rhythm y axis translated", figure.layout.yaxis.title.text == "Y2")
    check("rhythm x axis translated", figure.layout.xaxis.title.text == "X2")
    check("rhythm hover translated", "ENTRY2" in figure.data[0].hovertemplate and "COMP2" in figure.data[0].hovertemplate)
    check("rhythm hover keeps its placeholders", "%{customdata[3]}" in figure.data[0].hovertemplate and "%{y:.4f}" in figure.data[0].hovertemplate)
    check("rhythm neutral line translated", figure.layout.annotations[0].text == "NEUTRAL2")
    check("rhythm sentiment translated in the hover data", figure.data[0].customdata[0][1] == "POS2")
    figure = charts.build_emotion_doughnut(counts, False, labels)
    check("doughnut labels translated", list(figure.data[0].labels) == ["J HAPPY2", "S SAD2"])
    check("doughnut hover translated", "entries2" in figure.data[0].hovertemplate)
    figure = charts.build_emotion_bar(counts, False, labels)
    check("emotion bar labels translated", list(figure.data[0].y) == ["J HAPPY2", "S SAD2"])
    check("emotion bar axis translated", figure.layout.xaxis.title.text == "ENTRIES2")
    figure = charts.build_sentiment_bar(sentiments, labels)
    check("sentiment bar labels translated", list(figure.data[0].x) == ["POS2", "NEG2"])
    check("sentiment bar axis translated", figure.layout.xaxis.title.text == "SENT2")
    check("empty data still gives no chart", charts.build_rhythm_figure([], labels) is None)

    # --- Translation files ---
    names = [name for name, _ in EMOTION_DISPLAY.values()]
    english = load("en")
    check("every emotion name has a key", all(charts.emotion_key(name) in english for name in names))
    check(
        "the English text equals the backend's name",
        all(english[charts.emotion_key(name)] == name for name in names),
    )
    source = (ROOT / "frontend" / "charts.py").read_text(encoding="utf-8")
    chart_keys = sorted(set(re.findall(r'label_text\(\s*labels,\s*"(ch_[a-z_]+)"', source)))
    check("the chart keys are found in charts.py", len(chart_keys) >= 9)
    needed = chart_keys + [charts.emotion_key(name) for name in names]
    for code in LANGUAGES:
        texts = load(code)
        check(f"{code}: every chart text and emotion name exists", all(key in texts for key in needed))
        check(f"{code}: none are empty", all(texts[key].strip() for key in needed if key in texts))

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()