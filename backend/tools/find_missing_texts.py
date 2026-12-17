"""List the screen texts the frontend asks for that are missing from the language files.

Run from the project root:
    python backend/tools/find_missing_texts.py
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCALES = ROOT / "backend" / "app" / "locales"
LANGUAGES = ("en", "hi", "te", "ta", "ml", "kn", "mr")
SHOW_LIMIT = 12

# screen("key", ...), tr("key", ...), trf("key", ...), including localization.tr(...)
NAMED = re.compile(r'\b(?:screen|tr|trf)\(\s*"([a-z0-9_]+)"')
# the same calls where the key is built from parts, e.g. tr(f"rep_lean_{level}", ...)
BUILT = re.compile(r'\b(?:screen|tr|trf)\(\s*f"([^"]+)"')


def load(code):
    return json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8-sig"))


def main():
    used = {}
    built = {}
    for path in sorted((ROOT / "frontend").glob("*.py")):
        if path.name == "localization.py":  # its docstring contains an example call
            continue
        source = path.read_text(encoding="utf-8")
        for key in NAMED.findall(source):
            used.setdefault(key, set()).add(path.name)
        for key in BUILT.findall(source):
            built.setdefault(key, set()).add(path.name)

    print(f"The frontend asks for {len(used)} texts by name.\n")
    for code in LANGUAGES:
        texts = load(code)
        missing = sorted(key for key in used if key not in texts)
        if not missing:
            print(f"{code}: nothing missing")
            continue
        print(f"{code}: {len(missing)} missing")
        for key in missing[:SHOW_LIMIT]:
            print(f"    {key}   (used in {', '.join(sorted(used[key]))})")
        if len(missing) > SHOW_LIMIT:
            print(f"    ... and {len(missing) - SHOW_LIMIT} more")

    if built:
        print("\nTexts whose name is built from parts (these cannot be checked automatically):")
        for key, files in sorted(built.items()):
            print(f"    {key}   (used in {', '.join(sorted(files))})")


if __name__ == "__main__":
    main()