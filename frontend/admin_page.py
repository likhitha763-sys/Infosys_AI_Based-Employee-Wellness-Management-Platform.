"""Admin page: app-wide totals only. No journal text and no per-user details."""

import pandas as pd
import streamlit as st

import api_client

# --- Colours: change the hex codes here and the whole page follows -----------
ORANGE = "#FF9900"      # main accent (headings underline, charts)
NAVY = "#232F3E"        # dark blue (numbers, card border)
LIGHT_GREY = "#F2F3F3"  # card background
GREEN = "#2E7D32"       # accepted suggestions
RED = "#C62828"         # rejected suggestions

CHART_COLORS = {
    "sentiment": NAVY,
    "emotion": ORANGE,
    "language": "#5B7C99",
}

STYLE = f"""
<style>
[data-testid="stMetric"] {{
    background-color: {LIGHT_GREY};
    border-left: 6px solid {ORANGE};
    border-radius: 8px;
    padding: 12px 16px;
}}
[data-testid="stMetric"] label, [data-testid="stMetric"] p {{
    color: {NAVY};
}}
[data-testid="stMetricValue"] {{
    color: {NAVY};
    font-weight: 700;
}}
</style>
"""


def show_counts(title, counts, color):
    """A bar chart for a {label: number} dictionary, in one colour."""
    st.subheader(title)
    if not counts:
        st.caption("No data yet.")
        return
    st.bar_chart(pd.Series(counts).sort_values(ascending=False), color=color)


def show_choices(accepted, rejected):
    """Accepted and rejected suggestions side by side, in two colours."""
    st.subheader("Suggestion choices")
    if accepted + rejected == 0:
        st.caption("No data yet.")
        return
    table = pd.DataFrame(
        {"accepted": [accepted], "rejected": [rejected]}, index=["Choices"]
    )
    st.bar_chart(table, color=[GREEN, RED])


def render_admin():
    token = st.session_state["token"]
    st.markdown(STYLE, unsafe_allow_html=True)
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
        show_counts("Entries by sentiment", analyses["by_sentiment"], CHART_COLORS["sentiment"])
        show_counts("Users by language", users["by_language"], CHART_COLORS["language"])
    with right:
        show_counts("Entries by detected emotion", analyses["by_emotion"], CHART_COLORS["emotion"])
        show_choices(suggestions["accepted"], suggestions["rejected"])

    st.caption(
        "With only a few users, small counts can point to one person. "
        "Treat very small numbers carefully."
    )