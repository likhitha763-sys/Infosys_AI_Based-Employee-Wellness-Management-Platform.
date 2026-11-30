"""Check language support: translation files, fallback, and saving a language.

Uses an in-memory database, so your real moodmentor.db is never touched.
Run from the project root:
    python backend/tests/check_language.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app import i18n, models
from backend.app.database import Base
from backend.app.users import UnsupportedLanguageError, set_preferred_language

failures = []


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


def main():
    english = i18n._TRANSLATIONS["en"]
    check("English texts are loaded", len(english) > 0)

    for code in i18n.SUPPORTED_LANGUAGES:
        texts = i18n._TRANSLATIONS[code]
        check(f"{code}: has every English key", set(english) <= set(texts))
        check(f"{code}: has no unknown keys (typo check)", set(texts) <= set(english))
        check(f"{code}: no empty texts", all(str(v).strip() for v in texts.values()))

    check("unknown code falls back to English", i18n.get_translations("xx") == english)
    check("unknown key returns the key", i18n.translate("no_such_key", "hi") == "no_such_key")
    check(
        "Hindi differs from English",
        i18n.translate("nav_history", "hi") != i18n.translate("nav_history", "en"),
    )

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        user = models.User(full_name="Test", email="t@example.com", password_hash="x")
        db.add(user)
        db.commit()
        db.refresh(user)
        check("a new user defaults to English", user.preferred_language == "en")

        set_preferred_language(db, user, "  TE ")
        check("language is saved in clean lowercase", user.preferred_language == "te")

        try:
            set_preferred_language(db, user, "xx")
            rejected = False
        except UnsupportedLanguageError:
            rejected = True
        check("an unsupported language is rejected", rejected)
        check("a rejected change keeps the old language", user.preferred_language == "te")
        user_id = user.id

    with Session(engine) as db:
        saved = db.get(models.User, user_id).preferred_language
        check("the language is still there in a fresh session", saved == "te")

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()