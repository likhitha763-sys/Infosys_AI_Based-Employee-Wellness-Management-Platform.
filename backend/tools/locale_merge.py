"""Shared helper for the add_*_texts.py scripts.

Merges new texts into every language file in backend/app/locales. A key that
already exists is never overwritten. Nothing is written unless all seven
languages have the same number of texts and the {placeholders} match English.
"""

import json
import re
import sys
from pathlib import Path

LOCALES = Path(__file__).resolve().parents[1] / "app" / "locales"
LANGUAGES = ("en", "hi", "te", "ta", "ml", "kn", "mr")


def placeholders(text):
    return set(re.findall(r"\{(\w+)\}", text))


def check(keys, columns):
    """Return a list of problems (empty if the texts are fine)."""
    problems = []
    if len(set(keys)) != len(keys):
        problems.append("the list of keys has a duplicate")
    for code in LANGUAGES:
        values = columns.get(code)
        if values is None:
            problems.append(f"{code}: missing")
        elif len(values) != len(keys):
            problems.append(f"{code}: {len(values)} texts but {len(keys)} keys")
    if problems:
        return problems
    for code in LANGUAGES:
        for key, english, text in zip(keys, columns["en"], columns[code]):
            if not text.strip():
                problems.append(f"{code}.{key}: empty")
            elif placeholders(text) != placeholders(english):
                problems.append(f"{code}.{key}: {{placeholders}} do not match English")
    return problems


def merge(keys, columns):
    problems = check(keys, columns)
    if problems:
        print("Nothing was changed. Fix these first:")
        for problem in problems:
            print("  " + problem)
        sys.exit(1)
    for code in LANGUAGES:
        path = LOCALES / f"{code}.json"
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        added = 0
        for key, text in zip(keys, columns[code]):
            if key in data:
                if data[key] != text:
                    print(f"  {code}: kept your existing text for '{key}'")
                continue
            data[key] = text
            added += 1
        if added:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{code}: {added} added")