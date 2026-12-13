"""Admin page: app-wide totals only. No journal text and no per-user details."""

import altair as alt
import pandas as pd
import streamlit as st

import api_client
import localization

tr = localization.tr    # tr("key", "English text"): translated text, English as backup
trf = localization.trf  # like tr(), with {placeholders}

USERS_PAGE_SIZE = 10

# --- Colours: change the hex codes here and the page follows -----------------
CARD_ACCENT = "#FF9900"  # orange edge on the number cards
NAVY = "#232F3E"         # dark blue text
LIGHT_GREY = "#F2F3F3"   # card background
GREEN = "#2E7D32"        # accepted suggestions
RED = "#C62828"          # rejected suggestions
STEEL = "#5B7C99"        # users-by-language chart
NEUTRAL_GREY = "#BAB0AC"

# Sentiment: blue, orange, yellow (keyed by the backend's English label)
SENTIMENT_COLORS = {
    "Positive": "#4C78A8",  # blue
    "Negative": "#F58518",  # orange
    "Neutral": "#EECA3B",   # yellow
}

# Emotions: same colours as the legend in your dashboard chart
EMOTION_COLORS = {
    "Happiness": "#4C78A8",      # blue
    "Sadness": "#F58518",        # orange
    "Confusion": "#54A24B",      # green
    "Disappointment": "#E45756", # red
    "Excitement": "#72B7B2",     # teal
    "Anger": "#EECA3B",          # yellow
    "Love": "#B279A2",           # purple-pink
    "Unknown": NEUTRAL_GREY,
}
# Emotions that have no colour above get one of these, in order.
EMOTION_FALLBACKS = ["#FF9DA6", "#9D755D", "#79706E", "#D67195", "#8CD17D"]

STYLE = f"""
<style>
[data-testid="stMetric"] {{
    background-color: {LIGHT_GREY};
    border-left: 6px solid {CARD_ACCENT};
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


def display_emotion(label):
    """The name shown on the dashboard: the model's 'joy' is shown as Happiness.

    Emotion names are still English here (not translated yet).
    """
    return "Happiness" if label == "joy" else label.capitalize()


def coloured_bars(counts, colors, fallback_colors=()):
    """A bar chart where every label has its own colour, with a legend."""
    labels = sorted(counts, key=counts.get, reverse=True)
    spare = iter(fallback_colors)
    palette = [colors.get(label) or next(spare, NEUTRAL_GREY) for label in labels]
    data = pd.DataFrame({"label": labels, "count": [counts[label] for label in labels]})
    chart = (
        alt.Chart(data)
        .mark_bar()
        .encode(
            x=alt.X("label:N", sort=labels, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("count:Q", title=None, axis=alt.Axis(tickMinStep=1)),
            color=alt.Color(
                "label:N",
                scale=alt.Scale(domain=labels, range=palette),
                legend=alt.Legend(title=None),
            ),
            tooltip=[
                alt.Tooltip("label:N", title=tr("admin_col_name", "Name")),
                alt.Tooltip("count:Q", title=tr("admin_col_entries", "Saved entries")),
            ],
        )
        .properties(height=260)
    )
    st.altair_chart(chart)


def show_coloured(title, counts, colors, fallback_colors=()):
    st.subheader(title)
    if not counts:
        st.caption(tr("admin_no_data", "No data yet."))
        return
    coloured_bars(counts, colors, fallback_colors)


def show_counts(title, counts, color):
    """A one-colour bar chart for a {label: number} dictionary."""
    st.subheader(title)
    if not counts:
        st.caption(tr("admin_no_data", "No data yet."))
        return
    st.bar_chart(pd.Series(counts).sort_values(ascending=False), color=color)


def show_choices(accepted, rejected):
    """Accepted and rejected suggestions side by side, in two colours."""
    st.subheader(tr("admin_chart_choices", "Suggestion choices"))
    if accepted + rejected == 0:
        st.caption(tr("admin_no_data", "No data yet."))
        return
    table = pd.DataFrame(
        {
            tr("admin_accepted", "Accepted"): [accepted],
            tr("admin_rejected", "Rejected"): [rejected],
        },
        index=[tr("admin_chart_choices", "Suggestion choices")],
    )
    st.bar_chart(table, color=[GREEN, RED])


def change_users_page(step):
    """Button callback: move to the previous or next page of users."""
    st.session_state["admin_users_page"] = max(
        0, st.session_state.get("admin_users_page", 0) + step
    )


def users_table(items):
    """The table for one page of users."""
    roles = {
        "Admin": tr("admin_role_admin", "Admin"),
        "User": tr("admin_role_user", "User"),
    }
    return pd.DataFrame(
        {
            tr("admin_col_id", "ID"): [item["id"] for item in items],
            tr("admin_col_name", "Name"): [item["full_name"] for item in items],
            tr("admin_col_email", "Email"): [item["email"] for item in items],
            tr("admin_col_role", "Role"): [roles.get(item["role"], item["role"]) for item in items],
            tr("admin_col_joined", "Joined"): [(item["joined"] or "")[:10] for item in items],
            tr("admin_col_entries", "Saved entries"): [item["entries"] for item in items],
            tr("admin_col_last", "Last entry"): [(item["last_entry_at"] or "-")[:10] for item in items],
        }
    )


def render_users(token, force=False):
    """The Users table: account details only, searchable and paged."""
    st.subheader(tr("admin_users_title", "Users"))
    st.caption(
        tr(
            "admin_users_note",
            "Account details only. Journal text is never shown here. Each time this list "
            "is loaded it is written to the audit log (the search text is not stored).",
        )
    )

    with st.form("admin_user_search"):
        text = st.text_input(
            tr("admin_users_search", "Search by name or email"),
            max_chars=100,
            key="admin_user_search_text",
        )
        submitted = st.form_submit_button(tr("admin_users_search_btn", "Search"))
    if submitted:
        st.session_state["admin_users_query"] = text.strip()
        st.session_state["admin_users_page"] = 0

    query = st.session_state.get("admin_users_query", "")
    page = st.session_state.get("admin_users_page", 0)
    admin_id = (st.session_state.get("user") or {}).get("id")
    key = (admin_id, query, page)

    # Streamlit reruns on every click. Fetch only when the search or page changes
    # (or on Refresh), so the audit log gets one line per real view.
    if force or st.session_state.get("admin_users_key") != key:
        data, error = api_client.get_admin_users(
            token, USERS_PAGE_SIZE, page * USERS_PAGE_SIZE, query
        )
        if error:
            st.error(error)
            return
        st.session_state["admin_users"] = data
        st.session_state["admin_users_key"] = key

    total = st.session_state["admin_users"]["total"]
    items = st.session_state["admin_users"]["items"]
    if not items:
        if page > 0:  # the page number is past the end
            st.session_state["admin_users_page"] = 0
            st.rerun()
        st.info(tr("admin_no_match", "No users match your search."))
        return

    st.dataframe(users_table(items), hide_index=True)

    last_page = (total - 1) // USERS_PAGE_SIZE
    previous_column, label_column, next_column = st.columns([1, 2, 1])
    previous_column.button(
        tr("admin_previous", "Previous"), key="admin_users_previous",
        on_click=change_users_page, args=(-1,), disabled=page == 0,
    )
    label_column.caption(
        trf(
            "admin_page_label", "Page {page} of {pages} ({total} users)",
            page=page + 1, pages=last_page + 1, total=total,
        )
    )
    next_column.button(
        tr("admin_next", "Next"), key="admin_users_next",
        on_click=change_users_page, args=(1,), disabled=page >= last_page,
    )


def render_admin():
    token = st.session_state["token"]
    st.markdown(STYLE, unsafe_allow_html=True)
    st.title(tr("admin_title", "Admin dashboard"))
    st.info(
        tr(
            "admin_privacy_notice",
            "This page shows totals only. It never shows anyone's journal text, "
            "and it does not link emotions to named users. Every view is recorded "
            "in the audit log.",
        )
    )

    # Streamlit reruns the page on every click. Load once, then only on Refresh,
    # so the audit log gets one line per real view and not one per click.
    refresh = st.button(tr("admin_refresh", "Refresh"), key="admin_refresh")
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

    first_row = st.columns(4)
    first_row[0].metric(tr("admin_registered_users", "Registered users"), users["total"])
    first_row[1].metric(
        tr("admin_users_with_entries", "Users with saved entries"), users["with_saved_entries"]
    )
    first_row[2].metric(tr("admin_active_7", "Active, last 7 days"), users["active_last_7_days"])
    first_row[3].metric(tr("admin_active_30", "Active, last 30 days"), users["active_last_30_days"])

    second_row = st.columns(4)
    second_row[0].metric(
        tr("admin_new_accounts_7", "New accounts, last 7 days"), users["new_last_7_days"]
    )
    second_row[1].metric(tr("admin_saved_analyses", "Saved analyses"), analyses["total"])
    second_row[2].metric(
        tr("admin_screen_consent", "Screen-time consent"),
        f"{users['screen_time_consent_percent']}%",
    )
    st.caption(
        tr(
            "admin_active_note",
            "Active means the person saved at least one entry in that period. "
            "Logins and entries analysed without saving are not counted.",
        )
    )
    st.caption(trf("admin_generated_at", "Generated at {time}", time=stats["generated_at"]))

    # Translate the labels for display; colours are looked up by the same translated label.
    sentiment_names = {
        "Positive": tr("admin_sentiment_positive", "Positive"),
        "Negative": tr("admin_sentiment_negative", "Negative"),
        "Neutral": tr("admin_sentiment_neutral", "Neutral"),
    }
    sentiments = {
        sentiment_names.get(label, label): count
        for label, count in analyses["by_sentiment"].items()
    }
    sentiment_colors = {sentiment_names[name]: color for name, color in SENTIMENT_COLORS.items()}

    language_names = localization.language_options()
    languages = {
        language_names.get(code, code): count for code, count in users["by_language"].items()
    }
    emotions = {
        display_emotion(label): count for label, count in analyses["by_emotion"].items()
    }

    left, right = st.columns(2)
    with left:
        show_coloured(tr("admin_chart_sentiment", "Entries by sentiment"), sentiments, sentiment_colors)
        show_counts(tr("admin_chart_language", "Users by language"), languages, STEEL)
    with right:
        show_coloured(
            tr("admin_chart_emotion", "Entries by detected emotion"),
            emotions, EMOTION_COLORS, EMOTION_FALLBACKS,
        )
        show_choices(suggestions["accepted"], suggestions["rejected"])

    st.caption(
        tr(
            "admin_small_counts",
            "With only a few users, small counts can point to one person. "
            "Treat very small numbers carefully.",
        )
    )

    st.divider()
    render_users(token, force=refresh)