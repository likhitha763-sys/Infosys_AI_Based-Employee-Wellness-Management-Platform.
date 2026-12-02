"""Check every menu entry has a translation in every language.

Run from the project root:
    python frontend/tests/check_menu_translations.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "frontend"))
sys.path.insert(0, str(ROOT))

import analysis_page
from backend.app import i18n

failures = []


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


english = i18n._TRANSLATIONS["en"]
check("every menu page has a translation key", set(analysis_page.MENU_PAGES) <= set(analysis_page.MENU_KEYS))
check("no stray keys in MENU_KEYS", set(analysis_page.MENU_KEYS) <= set(analysis_page.MENU_PAGES))

for page, key in analysis_page.MENU_KEYS.items():
    check(f"'{page}': English text is unchanged", english.get(key) == page)

for code, texts in i18n._TRANSLATIONS.items():
    keys = list(analysis_page.MENU_KEYS.values()) + ["menu_label", "welcome_user"]
    check(f"{code}: all menu texts exist", all(texts.get(key) for key in keys))
    check(f"{code}: welcome text keeps the {{name}} placeholder", "{name}" in texts["welcome_user"])

if failures:
    print(f"\n{len(failures)} check(s) FAILED.")
    sys.exit(1)
print("\nAll checks passed.")