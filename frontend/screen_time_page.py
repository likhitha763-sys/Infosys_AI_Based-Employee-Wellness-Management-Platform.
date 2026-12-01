"""Screen-time page: opt-in switch, today's usage, and monthly analytics."""

import streamlit as st

import api_client
import charts
import localization
from screen_time_helpers import (
    activity_label,
    day_label,
    describe_insight,
    format_duration,
    month_label,
)


def text(key, default):
    """Translated text if one exists, otherwise the English default."""
    value = localization.t(key)
    return default if value == key else value


def render_screen_time():
    token = st.session_state["token"]
    st.title(text("nav_screen_time", "Screen Time"))

    flash = st.session_state.pop("st_flash", None)
    if flash:
        (st.success if flash[0] == "success" else st.error)(flash[1])

    settings, error = api_client.get_screen_time_settings(token)
    if error:
        st.error(error)
        return
    enabled = bool(settings["enabled"])

    render_consent(token, enabled)
    today_tab, month_tab = st.tabs(
        [text("st_tab_today", "Today"), text("st_tab_month", "Monthly analytics")]
    )
    with today_tab:
        render_today(token, enabled)
    with month_tab:
        render_month(token)
    render_delete(token)


# ---------------------------------------------------------------------------
# Opt-in switch and transparency
# ---------------------------------------------------------------------------


def render_consent(token, enabled):
    st.write(
        text(
            "st_transparency",
            "**What is tracked:** the time MoodMentor is open while you are signed in, and "
            "which part of the app you are in (for example the dashboard). "
            "Your journal text is never part of this. Records are stored with your account "
            "and date, and only you can see them. Tracking is off unless you turn it on, "
            "and you can turn it off or delete your records at any time.",
        )
    )
    nonce = st.session_state.get("st_toggle_nonce", 0)
    chosen = st.toggle(
        text("st_toggle", "Track my screen time in MoodMentor"),
        value=enabled,
        key=f"st_consent_{enabled}_{nonce}",
    )
    if chosen == enabled:
        return

    _, error = api_client.set_screen_time_enabled(token, chosen)
    if error:
        st.session_state["st_toggle_nonce"] = nonce + 1  # reset the switch to the saved value
        st.session_state["st_flash"] = ("error", error)
    else:
        st.session_state["screen_time_enabled"] = chosen
    st.rerun()


# ---------------------------------------------------------------------------
# Today
# ---------------------------------------------------------------------------


def render_today(token, enabled):
    data, error = api_client.get_screen_time_today(token)
    if error:
        st.error(error)
        return

    if not enabled:
        st.info(text("insight_tracking_off", "Screen-time tracking is off. Turn it on above to start recording."))

    left, right = st.columns([1, 2])
    left.metric(text("today_screen_time", "Today's screen time"), format_duration(data["total_seconds"]))
    left.button(text("st_refresh", "Refresh"), key="st_refresh_button")

    with right:
        labels = {name: activity_label(name, text) for name in data["activities"]}
        figure = charts.build_screen_time_activity_bar(data["activities"], labels)
        if figure is None:
            st.caption(text("st_nothing_today", "Nothing has been recorded today yet."))
        else:
            st.markdown(f"**{text('st_by_activity', 'Time by activity today')}**")
            st.plotly_chart(figure)


# ---------------------------------------------------------------------------
# Monthly analytics
# ---------------------------------------------------------------------------


def render_month(token):
    base, error = api_client.get_screen_time_month(token)
    if error:
        st.error(error)
        return

    months = [(item["year"], item["month"]) for item in base["available_months"]]
    choice = st.selectbox(
        text("st_choose_month", "Month"),
        months,
        format_func=lambda pair: month_label(*pair),
        key="st_month_choice",
    )
    if choice == (base["year"], base["month"]):
        data = base
    else:
        data, error = api_client.get_screen_time_month(token, *choice)
        if error:
            st.error(error)
            return

    cards = st.columns(4)
    cards[0].metric(text("st_total_month", "Total this month"), format_duration(data["total_seconds"]))
    cards[1].metric(
        text("st_average", "Average per day used"),
        format_duration(data["average_seconds_per_active_day"]),
        delta=(f"{data['average_change_percent']:+d}%" if data["average_change_percent"] is not None else None),
        delta_color="off",
        help=text("st_average_help", "Average over days with recorded usage, compared with the previous month."),
    )
    most, least = data["most_active_day"], data["least_active_day"]
    cards[2].metric(
        text("st_most_active", "Most active day"),
        day_label(most["date"]) if most else "-",
        format_duration(most["seconds"]) if most else None,
        delta_color="off",
    )
    cards[3].metric(
        text("st_least_active", "Least active day"),
        day_label(least["date"]) if least else "-",
        format_duration(least["seconds"]) if least else None,
        delta_color="off",
    )
    st.caption(
        text("st_days_note", "Based on {days} day(s) with recorded usage.").format(days=data["days_with_data"])
    )

    daily_tab, trend_tab, weekly_tab, activity_tab = st.tabs(
        [
            text("st_chart_daily", "Daily"),
            text("st_chart_trend", "Trend"),
            text("st_chart_weekly", "Weekly"),
            text("st_chart_activity", "By activity"),
        ]
    )
    show_chart(daily_tab, charts.build_screen_time_daily_bar(data["days"]))
    show_chart(
        trend_tab,
        charts.build_screen_time_line(data["days"], data["average_seconds_per_active_day"]),
    )
    with weekly_tab:
        st.caption(text("st_weeks_note", "Weeks start on Monday. The first and last week may be partial."))
    show_chart(weekly_tab, charts.build_screen_time_weekly_bar(data["weeks"]))
    labels = {name: activity_label(name, text) for name in data["activities"]}
    show_chart(activity_tab, charts.build_screen_time_activity_bar(data["activities"], labels))

    st.subheader(text("st_insights", "Simple insights"))
    for insight in data["insights"]:
        sentence = describe_insight(insight, text)
        if sentence:
            st.info(sentence)
    st.caption(
        text(
            "st_not_advice",
            "These are simple observations about how much you use the app. "
            "They are not health advice or a diagnosis.",
        )
    )


def show_chart(container, figure):
    with container:
        if figure is None:
            st.caption(text("st_no_chart", "No usage has been recorded for this view yet."))
        else:
            st.plotly_chart(figure)


# ---------------------------------------------------------------------------
# Delete records
# ---------------------------------------------------------------------------


def _delete_records(token):
    """Button callback: delete the records and reset the confirmation box."""
    _, error = api_client.delete_screen_time(token)
    st.session_state["st_delete_confirm"] = False
    st.session_state["st_flash"] = (
        ("error", error) if error else ("success", "Your screen-time records were deleted.")
    )


def render_delete(token):
    with st.expander(text("st_delete_title", "Delete my screen-time records")):
        st.write(
            text(
                "st_delete_text",
                "This permanently deletes all of your recorded screen time. "
                "Your journal entries and other data are not affected.",
            )
        )
        confirmed = st.checkbox(
            text("st_delete_confirm", "I understand this cannot be undone"),
            key="st_delete_confirm",
        )
        st.button(
            text("st_delete_button", "Delete my records"),
            key="st_delete_button",
            disabled=not confirmed,
            on_click=_delete_records,
            args=(token,),
        )