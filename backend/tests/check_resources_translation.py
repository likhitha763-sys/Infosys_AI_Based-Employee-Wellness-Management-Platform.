"""Check the translated Wellness Resources content.

Run from the project root:
    python backend/tests/check_resources_translation.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.app import resources  # noqa: E402
from backend.app.i18n import SUPPORTED_LANGUAGES  # noqa: E402

failures = []


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


def load(code):
    path = ROOT / "backend" / "app" / "locales" / f"{code}.json"
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main():
    english = resources.get_resources()
    ids = [item["id"] for item in english["items"]]
    steps = [len(item["steps"]) for item in english["items"]]
    numbers = [contact["contact"] for contact in english["help_contacts"]]

    check("English is the default", resources.get_resources("en") == english)
    check("an unsupported language gives English", resources.get_resources("xx") == english)
    check("no language gives English", resources.get_resources(None) == english)
    check("the help numbers are 112 and Tele-MANAS", numbers == ["112", "14416 or 1-800-891-4416"])

    for code in SUPPORTED_LANGUAGES:
        check(f"{code}: the help title text exists", bool(load(code).get("rs_help_title", "").strip()))
        if code == "en":
            continue
        data = resources.get_resources(code)
        items = data["items"]
        check(f"{code}: same guides in the same order", [item["id"] for item in items] == ids)
        check(f"{code}: same number of steps", [len(item["steps"]) for item in items] == steps)
        check(
            f"{code}: every title and summary is translated",
            all(
                translated["title"] != original["title"] and translated["summary"] != original["summary"]
                for translated, original in zip(items, english["items"])
            ),
        )
        check(
            f"{code}: every step is translated",
            all(
                step != original_step
                for translated, original in zip(items, english["items"])
                for step, original_step in zip(translated["steps"], original["steps"])
            ),
        )
        check(
            f"{code}: categories are translated",
            {item["category"] for item in items}.isdisjoint({item["category"] for item in english["items"]}),
        )
        check(f"{code}: the disclaimer is translated", data["disclaimer"] != english["disclaimer"])
        check(f"{code}: the help numbers are unchanged", [c["contact"] for c in data["help_contacts"]] == numbers)
        check(
            f"{code}: no empty texts",
            all(
                item["title"].strip() and item["summary"].strip() and all(step.strip() for step in item["steps"])
                for item in items
            )
            and all(c["name"].strip() and c["note"].strip() for c in data["help_contacts"]),
        )

    # --- A broken translation must never break the page ---
    original = resources._translation
    try:
        resources._translation = lambda language: {
            "disclaimer": "D2",
            "categories": {},
            "items": {"slow-breathing": {"title": "T2", "summary": "S2", "steps": ["only one"]}},
            "help_contacts": {},
        }
        data = resources.get_resources("hi")
        check("a translation with the wrong number of steps falls back to English", data["items"][0] == english["items"][0])
        check("a guide without a translation falls back to English", data["items"][1] == english["items"][1])
        check("the disclaimer can still be translated", data["disclaimer"] == "D2")
        check("missing contact translations fall back to English", data["help_contacts"] == english["help_contacts"])
        resources._translation = lambda language: None
        check("no translation file gives English", resources.get_resources("hi") == english)
    finally:
        resources._translation = original

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()