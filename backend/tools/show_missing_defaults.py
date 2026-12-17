"""Show the English wording the pages use for every screen text that is missing
from the language files. It only reads files and changes nothing.

Run from the project root:
    python backend/tools/show_missing_defaults.py
"""

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ENGLISH = json.loads((ROOT / "backend" / "app" / "locales" / "en.json").read_text(encoding="utf-8-sig"))
HELPERS = {"screen", "tr", "trf"}


def helper_name(function):
    if isinstance(function, ast.Name):
        return function.id
    if isinstance(function, ast.Attribute):
        return function.attr
    return None


def main():
    found = {}
    for path in sorted((ROOT / "frontend").glob("*.py")):
        if path.name == "localization.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and helper_name(node.func) in HELPERS and len(node.args) >= 2):
                continue
            key_node, default_node = node.args[0], node.args[1]
            if not (isinstance(key_node, ast.Constant) and isinstance(key_node.value, str)):
                continue
            key = key_node.value
            if key in ENGLISH:
                continue
            try:
                default = ast.literal_eval(default_node)
            except Exception:
                default = "(not plain text in the code) " + ast.unparse(default_node)[:150]
            found.setdefault(key, (path.name, node.lineno, default))

    print(f"{len(found)} texts are missing from the language files.\n")
    for key, (file_name, line, default) in sorted(found.items()):
        print(f"{key}   ({file_name}, line {line})")
        print(f"    {default!r}\n")


if __name__ == "__main__":
    main()