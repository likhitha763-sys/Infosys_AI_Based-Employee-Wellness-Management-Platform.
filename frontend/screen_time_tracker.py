"""Counts active time in MoodMentor for users who opted in.

Every HEARTBEAT_SECONDS the browser tab asks the backend to add the time since
the last heartbeat. The backend ignores it unless the user has opted in. Time
away (no heartbeat for more than 2 minutes) is never counted.
"""

import time
import streamlit as st

import api_client

HEARTBEAT_SECONDS = 30
IDLE_LIMIT_SECONDS = 300  # no clicks or typing for this long counts as inactive (my starting value)
ALLOWED_ACTIVITIES = ("dashboard", "journal", "recommendations", "goals", "other")
ACTIVITY_BY_PAGE = {"home": "dashboard"}


def set_activity(name):
    """Pages call this to say which part of the app the user is in."""
    st.session_state["activity"] = name if name in ALLOWED_ACTIVITIES else "other"


def tracking_enabled():
    """Whether this user opted in. Asked once per login, then remembered."""
    if "screen_time_enabled" not in st.session_state:
        token = st.session_state.get("token")
        if not token:
            return False
        try:
            data, error = api_client.get_screen_time_settings(token)
        except api_client.SessionExpiredError:
            return False
        if error or data is None:
            return False  # not remembered, so the next run tries again
        st.session_state["screen_time_enabled"] = bool(data["enabled"])
    return st.session_state["screen_time_enabled"]


def _beat():
    token = st.session_state.get("token")
    if not token or not tracking_enabled():
        return
    last_touch = st.session_state.get("_last_interaction")
    if last_touch is not None and time.time() - last_touch > IDLE_LIMIT_SECONDS:
        return  # the user has not touched the app for a while, so this time is not counted
    try:
        api_client.send_heartbeat(token, st.session_state.get("activity", "other"))
    except api_client.SessionExpiredError:
        pass  # the next page action will ask the user to log in again


if hasattr(st, "fragment"):

    @st.fragment(run_every=HEARTBEAT_SECONDS)
    def _timer():
        _beat()

else:  # older Streamlit: a heartbeat is sent whenever the user interacts

    def _timer():
        _beat()


def run(page):
    """Call once per script run while the user is logged in."""
    st.session_state["_last_interaction"] = time.time()
    if st.session_state.get("_activity_page") != page:
        st.session_state["_activity_page"] = page
        set_activity(ACTIVITY_BY_PAGE.get(page, "other"))
    _timer()