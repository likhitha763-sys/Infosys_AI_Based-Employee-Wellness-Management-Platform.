"""Chart builders for the dashboard (Plotly).

This module contains no Streamlit code, so the charts can be tested on their own.
Every function takes the data returned by GET /api/dashboard and returns a
Plotly figure, or None when there is nothing to draw.
"""

import html
from datetime import datetime, timezone

import plotly.graph_objects as go

SENTIMENT_ORDER = ("Positive", "Neutral", "Negative")
SENTIMENT_COLORS = {"Positive": "#2A9D8F", "Neutral": "#8D99AE", "Negative": "#E76F51"}
# Different shapes as well as colors, so the chart is readable without color vision.
SENTIMENT_SYMBOLS = {"Positive": "circle", "Neutral": "square", "Negative": "diamond"}
LINE_COLOR = "#4C78A8"
# A color-blind friendly palette for the emotion charts.
PALETTE = [
    "#4C78A8", "#F58518", "#54A24B", "#E45756", "#72B7B2",
    "#EECA3B", "#B279A2", "#FF9DA6", "#9D755D", "#BAB0AC",
]


def safe(text):
    """Escape text so it cannot be read as HTML formatting inside a chart."""
    return html.escape(str(text), quote=False)


def format_time(value):
    """Turn a stored UTC time (ISO text) into a readable form."""
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return moment.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return str(value)


def label_text(labels, key, default):
    """A chart text in the user's language (the English default if there is none)."""
    if labels and labels.get(key):
        return labels[key]
    return default


def emotion_key(name):
    """The translation key of an emotion's display name, e.g. 'Happiness' -> 'emo_happiness'."""
    return "emo_" + str(name).strip().lower().replace(" ", "_")


def translate_emotion_name(name, labels=None):
    """An emotion's name in the user's language (unchanged if there is no translation)."""
    if not name:
        return name
    return label_text(labels, emotion_key(name), name)


def translate_sentiment(sentiment, labels=None):
    """Positive, Neutral or Negative in the user's language."""
    return label_text(labels, "sent_" + str(sentiment).lower(), sentiment)


def emotion_label(name, emoji, labels=None):
    """Emoji and name together, or a note when no emotion was saved."""
    if name:
        return f"{emoji} {translate_emotion_name(name, labels)}"
    return label_text(labels, "ch_not_analyzed", "Not analyzed")


def filter_emotions(emotion_counts, include_non_emotions=False):
    """Keep real emotions; optionally also 'neutral' and 'no clear emotion'."""
    return [item for item in emotion_counts if include_non_emotions or item["is_emotion"]]


def chart_layout(figure, height):
    """Shared spacing for every chart."""
    figure.update_layout(height=height, margin=dict(l=10, r=10, t=30, b=10))
    return figure


# ---------------------------------------------------------------------------
# Emotional rhythm (line chart): compound sentiment score per entry
# ---------------------------------------------------------------------------


def build_rhythm_figure(rhythm, labels=None):
    """Line chart of each entry's compound score, in chronological order."""
    if not rhythm:
        return None

    entry_word = safe(label_text(labels, "ch_entry", "Entry"))
    compound_word = safe(label_text(labels, "ch_compound_score", "Compound score"))
    sentiment_word = safe(label_text(labels, "ch_sentiment", "Sentiment"))
    emotion_word = safe(label_text(labels, "ch_emotion", "Emotion"))

    numbers = [point["number"] for point in rhythm]
    scores = [point["compound_score"] for point in rhythm]
    details = [
        [
            format_time(point["created_at"]),
            translate_sentiment(point["sentiment"], labels),
            emotion_label(point.get("emotion_name"), point.get("emotion_emoji"), labels),
            safe(point["text_preview"]),
        ]
        for point in rhythm
    ]

    figure = go.Figure(
        go.Scatter(
            x=numbers,
            y=scores,
            mode="lines+markers",
            line=dict(color=LINE_COLOR, width=2),
            marker=dict(
                size=10,
                color=[SENTIMENT_COLORS.get(p["sentiment"], "#8D99AE") for p in rhythm],
                symbol=[SENTIMENT_SYMBOLS.get(p["sentiment"], "circle") for p in rhythm],
                line=dict(width=1, color="white"),
            ),
            customdata=details,
            hovertemplate=(
                f"<b>{entry_word} %{{x}}</b> (%{{customdata[0]}})<br>"
                f"{compound_word}: %{{y:.4f}}<br>"
                f"{sentiment_word}: %{{customdata[1]}}<br>"
                f"{emotion_word}: %{{customdata[2]}}<br>"
                "%{customdata[3]}<extra></extra>"
            ),
        )
    )
    figure.add_hline(
        y=0, line_dash="dash", line_color="#888888",
        annotation_text=label_text(labels, "ch_neutral_line", "Neutral (0)"),
        annotation_position="bottom right",
    )
    figure.update_layout(
        showlegend=False,
        yaxis=dict(
            title=label_text(labels, "ch_y_compound", "Compound sentiment score"),
            range=[-1.1, 1.1],
            tickvals=[-1, -0.5, 0, 0.5, 1],
            zeroline=False,
        ),
        xaxis=dict(
            title=label_text(labels, "ch_x_entry_number", "Entry number"),
            tickformat="d",
            dtick=1 if len(rhythm) <= 20 else None,
        ),
    )
    return chart_layout(figure, 380)


def build_emotion_doughnut(emotion_counts, include_non_emotions=False, labels=None):
    """Doughnut chart: the share of each detected emotion."""
    shown = filter_emotions(emotion_counts, include_non_emotions)
    if not shown:
        return None

    entries_word = safe(label_text(labels, "ch_entries_lower", "entries"))
    figure = go.Figure(
        go.Pie(
            labels=[emotion_label(item["name"], item["emoji"], labels) for item in shown],
            values=[item["count"] for item in shown],
            hole=0.5,
            sort=False,  # keep the order given (most frequent first)
            marker=dict(
                colors=[PALETTE[index % len(PALETTE)] for index in range(len(shown))],
                line=dict(color="white", width=2),
            ),
            textinfo="percent",
            textposition="auto",
            hovertemplate=f"%{{label}}<br>%{{value}} {entries_word} (%{{percent}})<extra></extra>",
        )
    )
    figure.update_layout(legend=dict(orientation="v"))
    return chart_layout(figure, 380)


def build_emotion_bar(emotion_counts, include_non_emotions=False, labels=None):
    """Horizontal bars: the number of entries per detected emotion."""
    shown = filter_emotions(emotion_counts, include_non_emotions)
    if not shown:
        return None

    entries_word = safe(label_text(labels, "ch_entries_lower", "entries"))
    total = sum(item["count"] for item in shown)
    figure = go.Figure(
        go.Bar(
            x=[item["count"] for item in shown],
            y=[emotion_label(item["name"], item["emoji"], labels) for item in shown],
            orientation="h",
            marker_color=[PALETTE[index % len(PALETTE)] for index in range(len(shown))],
            text=[f"{item['count']} ({round(100 * item['count'] / total, 1)}%)" for item in shown],
            textposition="outside",
            cliponaxis=False,
            hovertemplate=f"%{{y}}<br>%{{x}} {entries_word}<extra></extra>",
        )
    )
    figure.update_layout(
        showlegend=False,
        xaxis=dict(
            title=label_text(labels, "ch_entries", "Entries"), rangemode="tozero", tickformat="d"
        ),
        yaxis=dict(autorange="reversed"),
    )
    return chart_layout(figure, max(260, 45 * len(shown) + 100))


def build_sentiment_bar(sentiment_counts, labels=None):
    """Bar chart comparing how many entries are Positive, Neutral, and Negative."""
    by_label = {item["sentiment"]: item for item in sentiment_counts}
    ordered = [by_label[label] for label in SENTIMENT_ORDER if label in by_label]
    if not ordered:
        return None

    entries_word = safe(label_text(labels, "ch_entries_lower", "entries"))
    figure = go.Figure(
        go.Bar(
            x=[translate_sentiment(item["sentiment"], labels) for item in ordered],
            y=[item["count"] for item in ordered],
            marker_color=[SENTIMENT_COLORS[item["sentiment"]] for item in ordered],
            text=[f"{item['count']} ({item['percent']}%)" for item in ordered],
            textposition="outside",
            cliponaxis=False,
            hovertemplate=f"%{{x}}<br>%{{y}} {entries_word}<extra></extra>",
        )
    )
    figure.update_layout(
        showlegend=False,
        xaxis=dict(title=label_text(labels, "ch_sentiment", "Sentiment")),
        yaxis=dict(title=label_text(labels, "ch_entries", "Entries"), rangemode="tozero", tickformat="d"),
    )
    return chart_layout(figure, 380)

# ---------------------------------------------------------------------------
# Screen time (minutes in MoodMentor)
# ---------------------------------------------------------------------------


def _minutes(seconds):
    return round(seconds / 60, 1)


def _short_date(value):
    try:
        return datetime.fromisoformat(str(value)).strftime("%d %b")
    except ValueError:
        return str(value)


def _has_usage(days):
    return bool(days) and any(day["seconds"] > 0 for day in days)


def build_screen_time_daily_bar(days):
    """Bar chart: minutes on each day of the month."""
    if not _has_usage(days):
        return None
    figure = go.Figure(
        go.Bar(
            x=[day["date"] for day in days],
            y=[_minutes(day["seconds"]) for day in days],
            marker_color=LINE_COLOR,
            hovertemplate="%{x|%d %b %Y}<br>%{y} min<extra></extra>",
        )
    )
    figure.update_layout(
        showlegend=False,
        xaxis=dict(title="Day", tickformat="%d %b"),
        yaxis=dict(title="Minutes", rangemode="tozero"),
    )
    return chart_layout(figure, 360)


def build_screen_time_line(days, average_seconds=0):
    """Line chart: the day-by-day trend, with the average on days of use."""
    if not _has_usage(days):
        return None
    figure = go.Figure(
        go.Scatter(
            x=[day["date"] for day in days],
            y=[_minutes(day["seconds"]) for day in days],
            mode="lines+markers",
            line=dict(color=LINE_COLOR, width=2),
            marker=dict(size=7),
            hovertemplate="%{x|%d %b %Y}<br>%{y} min<extra></extra>",
        )
    )
    if average_seconds > 0:
        figure.add_hline(
            y=_minutes(average_seconds), line_dash="dash", line_color="#888888",
            annotation_text="Average on days used", annotation_position="top left",
        )
    figure.update_layout(
        showlegend=False,
        xaxis=dict(title="Day", tickformat="%d %b"),
        yaxis=dict(title="Minutes", rangemode="tozero"),
    )
    return chart_layout(figure, 360)


def build_screen_time_weekly_bar(weeks):
    """Bar chart: minutes per week (weeks start on Monday)."""
    if not weeks or not any(week["seconds"] > 0 for week in weeks):
        return None
    figure = go.Figure(
        go.Bar(
            x=[f"Week of {_short_date(week['week_start'])}" for week in weeks],
            y=[_minutes(week["seconds"]) for week in weeks],
            customdata=[week["days_with_data"] for week in weeks],
            marker_color=PALETTE[2],
            hovertemplate="%{x}<br>%{y} min<br>%{customdata} day(s) with usage<extra></extra>",
        )
    )
    figure.update_layout(showlegend=False, yaxis=dict(title="Minutes", rangemode="tozero"))
    return chart_layout(figure, 340)


def build_screen_time_activity_bar(activities, labels=None):
    """Horizontal bars: minutes per activity. `activities` is {name: seconds}."""
    shown = sorted(((n, s) for n, s in (activities or {}).items() if s > 0), key=lambda p: -p[1])
    if not shown:
        return None
    labels = labels or {}
    figure = go.Figure(
        go.Bar(
            x=[_minutes(seconds) for _, seconds in shown],
            y=[labels.get(name, name) for name, _ in shown],
            orientation="h",
            marker_color=[PALETTE[i % len(PALETTE)] for i in range(len(shown))],
            hovertemplate="%{y}<br>%{x} min<extra></extra>",
        )
    )
    figure.update_layout(
        showlegend=False,
        xaxis=dict(title="Minutes", rangemode="tozero"),
        yaxis=dict(autorange="reversed"),
    )
    return chart_layout(figure, max(220, 55 * len(shown) + 100))