"""List the texts that are still in English when the app is shown in another language.

It opens every page without a browser, in the chosen language, and lists the texts
that are mostly English. Your name and your own journal entries can show up too, so
ignore those. Nothing is saved and no screen time is recorded.

Run from the project root, with the backend running:
    python frontend/tests/find_english_on_screen.py te
(te = Telugu. Others: hi, mr, ta, ml, kn.)
"""

import getpass
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "frontend"))

from streamlit.testing.v1 import AppTest  # noqa: E402

import api_client  # noqa: E402

PAGES = [
    "Dashboard", "Wellness Check-in", "Model Performance", "Wellness Goals",
    "Wellness Resources", "My History", "Screen Time", "Privacy & Data",
]
ALLOWED_WORDS = (
    "MoodMentor", "VADER", "BERT", "RoBERTa", "GoEmotions", "TXT", "CSV", "JSON",
    "Tele-MANAS", "NLP", "API", "F1",
)
ENGLISH_ENTRY = "I am very happy today, but I am also a little nervous about tomorrow."
TELUGU_ENTRY = "ఈ రోజు నాకు చాలా కోపంగా ఉంది, ఎవరూ నా మాట వినడం లేదు."
TEXT_KINDS = ("title", "header", "subheader", "markdown", "caption", "text",
              "info", "warning", "error", "success")
WIDGET_KINDS = ("button", "checkbox", "toggle", "text_input", "text_area", "selectbox",
                "radio", "date_input", "number_input", "multiselect", "slider",
                "expander", "metric")


def safe(thing, name, default=None):
    try:
        return getattr(thing, name)
    except Exception:
        return default


def looks_english(text):
    cleaned = re.sub(r"[`*_#>~|]", " ", text)
    cleaned = re.sub(r"\{[^}]*\}", " ", cleaned)
    for word in ALLOWED_WORDS:
        cleaned = cleaned.replace(word, " ")
    ascii_letters = len(re.findall(r"[A-Za-z]", cleaned))
    other_letters = sum(1 for ch in cleaned if ch.isalpha() and not ch.isascii())
    return ascii_letters >= 4 and ascii_letters > other_letters


def collect(block):
    found = []

    def add(kind, value):
        if isinstance(value, str) and value.strip():
            found.append((kind, " ".join(value.split())))

    for kind in TEXT_KINDS:
        for element in safe(block, kind, []):
            add(kind, safe(element, "value"))
    for kind in WIDGET_KINDS:
        for element in safe(block, kind, []):
            add(kind + " label", safe(element, "label"))
            add(kind + " help", safe(element, "help"))
            add(kind + " placeholder", safe(element, "placeholder"))
            if kind == "metric":
                add("metric value", safe(element, "value"))
            for option in safe(element, "options") or []:
                add(kind + " option", option)
    for element in safe(block, "tabs", []):
        add("tab", safe(element, "label"))
    for element in safe(block, "dataframe", []):
        try:
            for column in element.value.columns:
                add("table column", str(column))
        except Exception:
            pass
    return list(dict.fromkeys(found))  # remove repeats, keep the order


def new_app(token, user, language, page):
    app = AppTest.from_file(str(ROOT / "frontend" / "app.py"), default_timeout=90)
    app.session_state["token"] = token
    app.session_state["user"] = user
    app.session_state["page"] = "home"
    app.session_state["language"] = language
    app.session_state["menu_page"] = page
    return app


def analyze_entry(app, text):
    app.text_area(key="text_input").set_value(text).run()
    app.button(key="text_button").click().run()


def report(label, app, lines, totals):
    items = collect(app.main)
    english = [(kind, text) for kind, text in items if looks_english(text)]
    totals.append((label, len(items), len(english)))
    lines.append(f"=== {label}: {len(items)} texts, {len(english)} still English ===")
    for item in app.exception:
        lines.append("  EXCEPTION: " + str(safe(item, "message", item))[:300])
    for kind, text in english:
        lines.append(f"  [{kind}] {text[:220]}")
    lines.append("")


def main():
    language = sys.argv[1] if len(sys.argv) > 1 else "te"
    if language == "en":
        print("Choose a language other than English, for example: te")
        sys.exit(1)
    if not api_client.backend_is_online():
        print("The backend is not running. Start it first, then run this again.")
        sys.exit(1)

    email = input("Email: ").strip()
    password = getpass.getpass("Password (hidden, never printed): ")
    data, error = api_client.login_user(email, password)
    if error:
        print("Login failed:", error)
        sys.exit(1)
    token, user = data["access_token"], data["user"]

    # Test visits must never be recorded as real screen time.
    api_client.send_heartbeat = lambda token, activity: ({"tracking": False}, None)

    lines, totals = [f"Language: {language}", ""], []
    for page in PAGES:
        app = new_app(token, user, language, page)
        app.run()
        report(page, app, lines, totals)

    # The report only appears after an analysis, so run two (nothing is saved).
    for label, text in (("Check-in after an English entry", ENGLISH_ENTRY),
                        ("Check-in after a Telugu entry", TELUGU_ENTRY)):
        try:
            app = new_app(token, user, language, "Wellness Check-in")
            app.session_state["consent"] = True
            app.session_state["save_results"] = False
            app.run()
            analyze_entry(app, text)
            report(label, app, lines, totals)
        except Exception as exc:
            lines.append(f"=== {label}: could not run ({type(exc).__name__}: {exc}) ===")
            lines.append("")

    lines.append("Summary")
    for label, total, english in totals:
        lines.append(f"  {label}: {english} of {total} texts still English")
    text = "\n".join(lines)
    out = ROOT / f"scratch_english_on_screen_{language}.txt"
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"\nThe same list was saved to {out.name}. It is only a scratch file: do not commit it.")


if __name__ == "__main__":
    main()