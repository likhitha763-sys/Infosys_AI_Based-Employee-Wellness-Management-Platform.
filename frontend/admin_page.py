"""Admin page: app-wide totals only. No journal text and no per-user details."""

import pandas as pd
import streamlit as st

import api_client


def show_counts(title, counts):
    """A small bar chart for a {label: number} dictionary."""
    st.subheader(title)
    if not counts:
        st.caption("No data yet.")
        return
    st.bar_chart(pd.Series(counts).sort_values(ascending=False))


def render_admin():
    token = st.session_state["token"]
    st.title("Admin dashboard")
    st.info(
        "This page shows totals only. It never shows anyone's journal text, "
        "and it does not link emotions to named users. Every view is recorded "
        "in the audit log."
    )

    # Streamlit reruns the page on every click. Load once, then only on Refresh,
    # so the audit log gets one line per real view and not one per click.
    refresh = st.button("Refresh", key="admin_refresh")
    if refresh or "admin_stats" not in st.session_state:
        stats, error = api_client.get_admin_stats(token)
        if error:
            st.error(error)
            return
        st.session_state["admin_stats"] = stats
    stats = st.session_state["admin_stats"]

    users = stats["users"]
    analyses = stats["analyses"]
    suggestions = stats["suggestions"]

    columns = st.columns(4)
    columns[0].metric("Registered users", users["total"])
    columns[1].metric("New in last 7 days", users["new_last_7_days"])
    columns[2].metric("Saved analyses", analyses["total"])
    columns[3].metric("Screen-time consent", f"{users['screen_time_consent_percent']}%")
    st.caption(f"Generated at {stats['generated_at']}")

    left, right = st.columns(2)
    with left:
        show_counts("Entries by sentiment", analyses["by_sentiment"])
        show_counts("Users by language", users["by_language"])
    with right:
        show_counts("Entries by detected emotion", analyses["by_emotion"])
        show_counts(
            "Suggestion choices",
            {"accepted": suggestions["accepted"], "rejected": suggestions["rejected"]},
        )

    st.caption(
        "With only a few users, small counts can point to one person. "
        "Treat very small numbers carefully."
    )