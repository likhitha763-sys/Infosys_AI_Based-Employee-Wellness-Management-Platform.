"""Check the translated Model Performance page.

Run from the project root:
    python frontend/tests/check_model_performance_translation.py
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "frontend"))

import model_performance_page as page  # noqa: E402

LANGUAGES = ("en", "hi", "te", "ta", "ml", "kn", "mr")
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


def main():
    # --- English output is unchanged ---
    check("a missing percentage is n/a", page.pct(None) == "n/a")
    check("a percentage has one decimal", page.pct(0.1234) == "12.3%")
    check("a number has three decimals", page.num(0.5) == "0.500")
    check("n/a can be translated", page.pct(None, "X") == "X" and page.num(None, "Y") == "Y")

    per_class = {"joy": {"precision": 0.5, "recall": 0.25, "f1": 0.333333, "support": 10}}
    table = page.per_class_table(per_class)
    check("English class table columns", list(table.columns) == ["Class", "Precision", "Recall", "F1", "Support"])
    check("class table values", list(table.iloc[0]) == ["joy", 0.5, 0.25, 0.333, 10])
    names = {"class": "C2", "precision": "P2", "recall": "R2", "f1": "F1", "support": "S2"}
    check("class table columns can be translated", list(page.per_class_table(per_class, names).columns) == ["C2", "P2", "R2", "F1", "S2"])

    figure = page.heatmap([[1, 2], [3, 4]], ["a", "b"], ["c", "d"], "T", "R", "C")
    check(
        "the English hover text is unchanged",
        figure.data[0].hovertemplate == "Actual: %{y}<br>Predicted: %{x}<br>Count: %{z}<extra></extra>",
    )
    figure = page.heatmap([[1, 2], [3, 4]], ["a", "b"], ["c", "d"], "T", "R", "C",
                          {"actual": "A2", "predicted": "P2", "count": "N2"})
    check(
        "the hover words can be translated",
        figure.data[0].hovertemplate == "A2: %{y}<br>P2: %{x}<br>N2: %{z}<extra></extra>",
    )

    # --- The texts ---
    english = page.TEXTS
    check("the page has 60 texts", len(english) == 60)
    source = (ROOT / "frontend" / "model_performance_page.py").read_text(encoding="utf-8")
    check(
        "every text is used on the page",
        all(source.count(f'"{key}"') >= 2 for key in english),
    )
    check("the page does not check translated labels", "startswith(" not in source)

    for code in LANGUAGES:
        texts = load(code)
        missing = [key for key in english if key not in texts]
        check(f"{code}: all 60 texts exist", not missing)
        check(f"{code}: none are empty", all(texts[key].strip() for key in english if key in texts))
        check(
            f"{code}: {{placeholders}} match the page",
            all(placeholders(texts[key]) == placeholders(english[key]) for key in english if key in texts),
        )
    check("English language file equals the page wording", all(load("en").get(k) == v for k, v in english.items()))

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()