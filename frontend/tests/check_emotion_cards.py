"""Check that the 'Emotions detected' cards show the emoji and the emotion name, and no code.

Run from the project root:
    python frontend/tests/check_emotion_cards.py
"""

import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"

SCRIPT = """
import sys
sys.path.insert(0, r"FRONTEND_PATH")
import dashboard_page

items = [
    {"emotion": "joy", "name": "Happiness", "emoji": "J", "count": 3, "percent": 75.0, "is_emotion": True},
    {"emotion": "sadness", "name": "Sadness", "emoji": "S", "count": 1, "percent": 25.0, "is_emotion": True},
]
dashboard_page.render_emotion_cards(items, dashboard_page.chart_labels())
""".replace("FRONTEND_PATH", str(FRONTEND))

failures = []


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


def main():
    app = AppTest.from_string(SCRIPT, default_timeout=60).run()
    check("the cards draw without an exception", not app.exception)

    markdown = [element.value for element in app.markdown]
    captions = [element.value for element in app.caption]
    everything = markdown + captions

    check("the first emoji is shown", "### J" in markdown)
    check("the second emoji is shown", "### S" in markdown)
    check("the first emotion name is shown on its own", "**Happiness**" in markdown)
    check("the second emotion name is shown on its own", "**Sadness**" in markdown)
    check("the entry counts are shown", "3 entries" in captions and "1 entry" in captions)
    check(
        "no code or dictionary text appears on the cards",
        not any("{'" in text or "ch_y_compound" in text or "emo_happiness" in text for text in everything),
    )

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()