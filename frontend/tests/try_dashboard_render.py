"""Draw the dashboard page without the app's safety net, so the real error shows.

The backend must be running. Nothing is saved. Run from the project root:
    python frontend/tests/try_dashboard_render.py
"""

import getpass
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
sys.path.insert(0, str(FRONTEND))

import api_client  # noqa: E402

SCRIPT = f'''
import sys
sys.path.insert(0, r"{FRONTEND}")
import dashboard_page
dashboard_page.render_mood_dashboard()
'''


def main():
    if not api_client.backend_is_online():
        print("The backend is not running. Start it first, then run this again.")
        sys.exit(1)

    email = input("Email: ").strip()
    password = getpass.getpass("Password (hidden, never printed): ")
    data, error = api_client.login_user(email, password)
    if error:
        print("Login failed:", error)
        sys.exit(1)

    app = AppTest.from_string(SCRIPT, default_timeout=90)
    app.session_state["token"] = data["access_token"]
    app.run()

    if not app.exception:
        print("\nThe dashboard drew without an exception.")
        print("Emotion cards drawn:", len([m for m in app.markdown if str(m.value).startswith("### ")]))
        return

    for item in app.exception:
        print("\nEXCEPTION:", getattr(item, "message", item))
        trace = getattr(item, "stack_trace", None)
        if trace:
            print("\n".join(str(line) for line in trace))


if __name__ == "__main__":
    main()