"""Plain helper functions for the screen-time page (no Streamlit code)."""

import calendar
from datetime import date

ACTIVITY_LABELS = {
    "dashboard": "Dashboard",
    "journal": "Journaling",
    "recommendations": "Recommendations",
    "goals": "Goals",
    "other": "Other",
}

# Observations come from the backend as codes. {words in braces} are filled in.
INSIGHT_TEXTS = {
    "tracking_off": "Screen-time tracking is off. Turn it on above if you would like to see your usage here.",
    "no_data": "No usage has been recorded for this month yet.",
    "limited_data": "Only {days} day(s) of usage are recorded so far, so these numbers may change as you use MoodMentor more.",
    "long_average": "On the days you use MoodMentor, you spend a fairly long time in it. Short breaks and time away from screens can be a nice balance.",
    "usage_up": "Your daily average is about {percent}% higher than last month.",
    "usage_down": "Your daily average is about {percent}% lower than last month.",
    "usage_steady": "Your daily average is similar to last month.",
}


def format_duration(total_seconds):
    """Seconds as hours and minutes, e.g. '1 h 05 min', '12 min', '< 1 min'."""
    total_seconds = int(total_seconds or 0)
    hours, minutes = divmod(total_seconds // 60, 60)
    if hours:
        return f"{hours} h {minutes:02d} min"
    if minutes:
        return f"{minutes} min"
    return "< 1 min" if total_seconds else "0 min"


def month_label(year, month):
    """'November 2026'."""
    return f"{calendar.month_name[month]} {year}"


def day_label(iso_date):
    """'09 Nov' from '2026-11-09'."""
    return date.fromisoformat(iso_date).strftime("%d %b")


def activity_label(name, lookup=None):
    """A readable activity name. `lookup(key, default)` can supply a translation."""
    default = ACTIVITY_LABELS.get(name, name.capitalize())
    return lookup(f"activity_{name}", default) if lookup else default


def describe_insight(insight, lookup=None):
    """One backend observation as a sentence, or None for an unknown code."""
    default = INSIGHT_TEXTS.get(insight.get("code"))
    if default is None:
        return None
    params = insight.get("params") or {}
    template = lookup(f"insight_{insight['code']}", default) if lookup else default
    try:
        return template.format(**params)
    except (KeyError, IndexError, ValueError):
        return default.format(**params)