"""Streamlit frontend for MoodMentor: chooses which page to show.

Run from the project root:
    python -m streamlit run frontend\\app.py
"""

import logging

import streamlit as st

import analysis_page
import api_client
import admin_page
import views
import screen_time_page
import screen_time_tracker

logger = logging.getLogger("moodmentor.frontend")

PAGES = {
    "landing": views.render_landing,
    "register": views.render_register,
    "login": views.render_login,
    "home": analysis_page.render_dashboard,
    "screen_time": screen_time_page.render_screen_time,
    "admin": admin_page.render_admin,
}


def choose_page(requested, logged_in, is_admin=False):
    """Decide which page to show. Logged-out visitors cannot see the dashboard."""
    if requested not in PAGES:
        return "landing"
    if requested in ("home", "screen_time", "admin") and not logged_in:
        return "login"
    if requested == "admin" and not is_admin:
        return "home"
    if requested in ("login", "register") and logged_in:
        return "home"
    return requested


def main():
    st.set_page_config(page_title="MoodMentor", page_icon="💬", layout="wide")

    st.session_state.setdefault("page", "landing")
    logged_in = views.is_logged_in()
    user = st.session_state.get("user") or {}
    page = choose_page(st.session_state["page"], logged_in, bool(user.get("is_admin")))
    st.session_state["page"] = page

    views.render_sidebar(logged_in)
    if logged_in:
        screen_time_tracker.run(page)

    try:
        PAGES[page]()
    except api_client.SessionExpiredError:
        # The login token expired: forget it and ask the user to log in again.
        views.log_out()
        st.session_state["notice"] = "Your session has expired. Please log in again."
        st.session_state["page"] = "login"
        st.rerun()
    except Exception:
        logger.exception("Unexpected error on page %s", page)
        st.error("Something unexpected went wrong. Please reload the page and try again.")


main()