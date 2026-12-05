"""Open every MoodMentor page without a browser and report what each one draws.

This finds out whether the blank-screen problem is in the Python code or in the
browser. The backend must be running. Nothing is saved: screen-time heartbeats
are switched off for this test, so it never records fake usage.

Run from the project root:
    python frontend/tests/try_app_render.py
"""

import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "frontend"))

import streamlit  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

import api_client  # noqa: E402

PAGES = [
    "Dashboard",
    "Wellness Check-in",
    "Model Performance",
    "Wellness Goals",
    "Wellness Resources",
    "My History",
    "Screen Time",
    "Privacy & Data",
]
KINDS = ("title", "subheader", "markdown", "caption", "metric", "expander", "button", "info", "warning", "error")


def count(block, kind):
    try:
        return len(getattr(block, kind))
    except Exception:
        return 0


def main():
    print("Streamlit version:", streamlit.__version__)
    if not api_client.backend_is_online():
        print("The backend is not running. Start it first, then run this again.")
        sys.exit(1)

    email = input("Email: ").strip()
    password = getpass.getpass("Password (hidden, never printed): ")
    data, error = api_client.login_user(email, password)
    if error:
        print("Login failed:", error)
        sys.exit(1)
    print("Login worked.\n")

    # Test visits must not be recorded as real screen time.
    api_client.send_heartbeat = lambda token, activity: ({"tracking": False}, None)

    for page in PAGES:
        app = AppTest.from_file(str(ROOT / "frontend" / "app.py"), default_timeout=90)
        app.session_state["token"] = data["access_token"]
        app.session_state["user"] = data["user"]
        app.session_state["page"] = "home"
        app.session_state["menu_page"] = page
        try:
            app.run()
        except Exception as exc:
            print(f"{page}: the run itself crashed: {type(exc).__name__}: {exc}\n")
            continue

        drawn = {kind: count(app.main, kind) for kind in KINDS if count(app.main, kind)}
        print(f"{page}:")
        print("  main area draws:", drawn or "NOTHING")
        for item in app.exception:
            print("  EXCEPTION:", getattr(item, "message", item))
        for item in app.error:
            print("  ERROR SHOWN ON SCREEN:", item.value)
        print()


if __name__ == "__main__":
    main()