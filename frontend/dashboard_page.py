"""The mood dashboard: summary cards, charts, emotion cards, and recent entries.

This file only handles the user interface. All numbers come from the
FastAPI backend (GET /api/dashboard), calculated from saved analyses.
Screen text goes through tr() and trf(), so it follows the language the user chose.
"""

import pandas as pd
import streamlit as st

import api_client
import charts
import views
from localization import tr, trf

RHYTHM_LIMITS = [20, 50, 100, 200]
RECENT_ENTRIES = 10
EMOTION_CARDS = 6

NO_EMOTIONS_NOTE = (
    "No emotions have been detected yet. Entries you analyze from now on "
    "will include one when emotion detection is switched on."
)
PARTIAL_EMOTIONS_NOTE = (
    "Emotion was detected for {with_emotion} of your {total} entries. Older entries, "
    "or entries analyzed while emotion detection was off, are left out of the emotion charts."
)
DEFAULT_COLUMN_NAMES = {
    "date": "Date",
    "text": "Text",
    "emotion": "Emotion",
    "sentiment": "Sentiment",
    "compound": "Compound",
}


# ---------------------------------------------------------------------------
# Text helpers (no screen code, so they can be tested)
# ---------------------------------------------------------------------------


def format_average(value):
    """The average compound score with a +/- sign and 3 decimals."""
    if value is None:
        return "—"
    if round(value, 3) == 0:
        return "0.000"
    return f"{value:+.3f}"


def describe_sentiment_leaders(labels, tie_text="tie", names=None):
    """Text for the most common sentiment (more than one label means a tie).
    names optionally maps "Positive" and so on to the words shown to the user.
    """
    if not labels:
        return "—"
    names = names or {}
    shown = [names.get(label, label) for label in labels]
    if len(shown) == 1:
        return shown[0]
    return " / ".join(shown) + f" ({tie_text})"


def describe_emotion_leaders(emotions, tie_text="tie", labels=None):
    """Text for the most common emotion (more than one means a tie)."""
    if not emotions:
        return "—"
    text = " / ".join(charts.emotion_label(item["name"], item["emoji"], labels) for item in emotions)
    return text if len(emotions) == 1 else f"{text} ({tie_text})"


def coverage_note(total, with_emotion, none_text=NO_EMOTIONS_NOTE, partial_text=PARTIAL_EMOTIONS_NOTE):
    """Explain when some entries have no saved emotion. None if all have one."""
    if total == 0 or with_emotion >= total:
        return None
    if with_emotion == 0:
        return none_text
    try:
        return partial_text.format(with_emotion=with_emotion, total=total)
    except (KeyError, IndexError, ValueError):
        return PARTIAL_EMOTIONS_NOTE.format(with_emotion=with_emotion, total=total)


def recent_entries_table(rhythm, count=RECENT_ENTRIES, column_names=None, sentiment_names=None, labels=None):
    """The newest entries first, as a table."""
    names = {**DEFAULT_COLUMN_NAMES, **(column_names or {})}
    sentiment_names = sentiment_names or {}
    newest_first = list(reversed(rhythm))[:count]
    return pd.DataFrame(
        {
            "#": [point["number"] for point in newest_first],
            names["date"]: [charts.format_time(point["created_at"]) for point in newest_first],
            names["text"]: [point["text_preview"] for point in newest_first],
            names["emotion"]: [
                charts.emotion_label(point.get("emotion_name"), point.get("emotion_emoji"), labels)
                for point in newest_first
            ],
            names["sentiment"]: [
                sentiment_names.get(point["sentiment"], point["sentiment"]) for point in newest_first
            ],
            names["compound"]: [point["compound_score"] for point in newest_first],
        }
    )


# ---------------------------------------------------------------------------
# Screen parts
# ---------------------------------------------------------------------------


def sentiment_names():
    """The sentiment labels in the user's language."""
    return {
        "Positive": tr("sent_positive", "Positive"),
        "Neutral": tr("sent_neutral", "Neutral"),
        "Negative": tr("sent_negative", "Negative"),
    }

CHART_TEXT_DEFAULTS = {
    "ch_y_compound": "Compound sentiment score",
    "ch_x_entry_number": "Entry number",
    "ch_neutral_line": "Neutral (0)",
    "ch_entry": "Entry",
    "ch_compound_score": "Compound score",
    "ch_sentiment": "Sentiment",
    "ch_emotion": "Emotion",
    "ch_entries": "Entries",
    "ch_entries_lower": "entries",
    "ch_not_analyzed": "Not analyzed",
}

EMOTION_NAME_DEFAULTS = {
    "emo_happiness": "Happiness", "emo_sadness": "Sadness", "emo_anger": "Anger",
    "emo_fear": "Fear", "emo_surprise": "Surprise", "emo_disgust": "Disgust",
    "emo_love": "Love", "emo_excitement": "Excitement", "emo_confusion": "Confusion",
    "emo_embarrassment": "Embarrassment", "emo_pride": "Pride",
    "emo_nervousness": "Nervousness", "emo_admiration": "Admiration",
    "emo_amusement": "Amusement", "emo_annoyance": "Annoyance",
    "emo_approval": "Approval", "emo_caring": "Caring", "emo_curiosity": "Curiosity",
    "emo_desire": "Desire", "emo_disappointment": "Disappointment",
    "emo_disapproval": "Disapproval", "emo_gratitude": "Gratitude",
    "emo_grief": "Grief", "emo_optimism": "Optimism", "emo_realization": "Realization",
    "emo_relief": "Relief", "emo_remorse": "Remorse", "emo_neutral": "Neutral",
    "emo_no_clear_emotion": "No clear emotion",
}


def chart_labels():
    """Every chart text and emotion name in the user's language, in one dictionary."""
    labels = {key: tr(key, default) for key, default in CHART_TEXT_DEFAULTS.items()}
    labels.update({key: tr(key, default) for key, default in EMOTION_NAME_DEFAULTS.items()})
    labels.update({"sent_" + name.lower(): text for name, text in sentiment_names().items()})
    return labels


def render_summary_cards(summary, labels=None):
    names = sentiment_names()
    tie = tr("dash_tie", "tie")
    cards = [
        (
            tr("dash_card_entries", "Journal entries"),
            str(summary["total_entries"]),
            tr("dash_card_entries_help", "Saved analyses in your account."),
        ),
        (
            tr("dash_card_avg", "Average sentiment"),
            format_average(summary["average_compound"]),
            tr(
                "dash_card_avg_help",
                "Average compound score, from -1 (very negative) to +1 (very positive).",
            ),
        ),
        (
            tr("dash_card_sent", "Most common sentiment"),
            describe_sentiment_leaders(summary["most_common_sentiments"], tie, names),
            tr("dash_card_sent_help", "The sentiment label that appears most often."),
        ),
        (
            tr("dash_card_emotion", "Most common emotion"),
            describe_emotion_leaders(summary["most_common_emotions"], tie, labels),
            tr(
                "dash_card_emotion_help",
                "The most frequent detected emotion. Neutral and 'no clear emotion' are not counted.",
            ),
        ),
    ]
    for column, (title, value, help_text) in zip(st.columns(4), cards):
        with column:
            with st.container(border=True):
                st.metric(title, value, help=help_text)


def show_chart(figure, key, empty_message):
    """Draw a chart, or an explanation if there is nothing to draw."""
    if figure is None:
        st.info(empty_message)
    else:
        st.plotly_chart(figure, key=key)


def render_emotion_cards(emotion_counts, labels=None):
    """Small emoji cards for the most frequent emotions."""
    top = emotion_counts[:EMOTION_CARDS]
    if not top:
        st.info(tr("dash_emotions_empty", "No specific emotions have been detected yet."))
        return
    one = tr("dash_entry_one", "entry")
    many = tr("dash_entry_many", "entries")
    for column, item in zip(st.columns(len(top)), top):
        with column:
            with st.container(border=True):
                st.markdown(f"### {item['emoji']}")
                name = charts.translate_emotion_name(item["name"], labels)
                st.write(f"**{name}**")
                st.caption(f"{item['count']} {one if item['count'] == 1 else many}")
                
def render_recommendation_stats(token):
    """How many suggestions the user accepted or rejected."""
    st.markdown("#### " + tr("rec_stats_title", "Your choices on suggestions"))
    data, error = api_client.get_recommendation_stats(token)
    if error:
        st.caption(error)
        return
    if data["total"] == 0:
        st.info(
            tr(
                "rec_stats_empty",
                "You have not responded to any suggestions yet. Open an entry's suggestions "
                "and choose “I'll try this” or “Not for me”.",
            )
        )
        return

    columns = st.columns(3)
    columns[0].metric(tr("rec_stat_accepted", "Accepted"), data["accepted"])
    columns[1].metric(tr("rec_stat_rejected", "Not for me"), data["rejected"])
    columns[2].metric(tr("rec_stat_rate", "Accepted share"), f"{data['accepted_percent']}%")

    names = {
        "sadness": tr("rec_cat_sadness", "Feeling low"),
        "anger": tr("rec_cat_anger", "Frustration"),
        "fear": tr("rec_cat_fear", "Worry"),
        "confusion": tr("rec_cat_confusion", "Confusion"),
        "joy": tr("rec_cat_joy", "Positive feelings"),
        "reflect": tr("rec_cat_reflect", "Reflection"),
    }
    table = pd.DataFrame(
        {
            tr("rec_stat_category", "Topic"): [
                names.get(item["category"], item["category"]) for item in data["categories"]
            ],
            tr("rec_stat_accepted", "Accepted"): [item["accepted"] for item in data["categories"]],
            tr("rec_stat_rejected", "Not for me"): [item["rejected"] for item in data["categories"]],
        }
    )
    st.dataframe(table, hide_index=True)


def render_mood_dashboard():
    """The whole dashboard tab."""
    token = st.session_state.get("token")

    title_column, limit_column = st.columns([3, 1])
    title_column.subheader(tr("dash_title", "Your mood dashboard"))
    limit = limit_column.selectbox(
        tr("dash_limit_label", "Entries in the line chart"),
        RHYTHM_LIMITS,
        index=1,
        key="dashboard_rhythm_limit",
    )

    data, error = api_client.get_dashboard(token, limit)
    if error:
        st.error(error)
        return

    summary = data["summary"]
    labels = chart_labels()
    st.caption(
        tr(
            "dash_intro",
            "Everything here is calculated from your saved analyses. Sentiment (positive, "
            "negative, or neutral) and detected emotion are separate results from two "
            "different tools.",
        )
    )

    if summary["total_entries"] == 0:
        st.info(
            tr(
                "dash_empty",
                "You have no saved analyses yet. Analyze some text in the other tabs and "
                "your dashboard will fill in here.",
            )
        )
        return

    note = coverage_note(
        summary["total_entries"],
        summary["entries_with_emotion"],
        none_text=tr("dash_cov_none", NO_EMOTIONS_NOTE),
        partial_text=tr("dash_cov_partial", PARTIAL_EMOTIONS_NOTE),
    )
    if note:
        st.caption(note)

    render_summary_cards(summary, labels)

    rhythm = data["rhythm"]
    left, right = st.columns([3, 2])
    with left:
        st.markdown("#### " + tr("dash_rhythm_title", "Emotional rhythm"))
        show_chart(
            charts.build_rhythm_figure(rhythm, labels),
            "dashboard_rhythm",
            tr("dash_rhythm_empty", "No entries to chart yet."),
        )
        caption = tr(
            "dash_rhythm_caption", "Each point is one entry's compound sentiment score (VADER)."
        )
        if len(rhythm) < summary["total_entries"]:
            caption += " " + trf(
                "dash_rhythm_showing",
                "Showing your newest {shown} of {total} entries.",
                shown=len(rhythm),
                total=summary["total_entries"],
            )
        st.caption(caption)

    with right:
        include = st.checkbox(
            tr("dash_include", "Include neutral and 'no clear emotion'"),
            value=False,
            key="dashboard_include_non_emotions",
            help=tr(
                "dash_include_help",
                "These are not specific emotions, so they are hidden by default.",
            ),
        )
        emotion_tab, counts_tab, sentiment_tab = st.tabs(
            [
                tr("dash_tab_mix", "Emotion mix"),
                tr("dash_tab_counts", "Emotion counts"),
                tr("dash_tab_sentiment", "Sentiment mix"),
            ]
        )
        no_emotions = tr(
            "dash_no_emotions_chart",
            "No specific emotions to show yet. Analyze more text, or turn on the option above.",
        )
        with emotion_tab:
            show_chart(
                charts.build_emotion_doughnut(data["emotion_counts"], include, labels),
                "dashboard_doughnut",
                no_emotions,
            )
            st.caption(tr("dash_mix_caption", "Percentages are shares of the emotions shown."))
        with counts_tab:
            show_chart(
                charts.build_emotion_bar(data["emotion_counts"], include, labels),
                "dashboard_emotion_bar",
                no_emotions,
            )
        with sentiment_tab:
            show_chart(
                charts.build_sentiment_bar(data["sentiment_counts"], labels),
                "dashboard_sentiment_bar",
                tr("dash_sent_empty", "No sentiment results yet."),
            )
            st.caption(
                tr("dash_sent_caption", "Counts of entries by VADER sentiment label.")
            )

    st.markdown("#### " + tr("dash_emotions_title", "Emotions detected"))
    
    render_emotion_cards(charts.filter_emotions(data["emotion_counts"], include, labels))

    st.markdown("#### " + tr("dash_recent_title", "Recent journal entries"))
    columns = {
        "date": tr("dash_col_date", "Date"),
        "text": tr("dash_col_text", "Text"),
        
        "emotion": tr("dash_col_emotion", "Emotion"),
        "sentiment": tr("dash_col_sentiment", "Sentiment"),
        "compound": tr("dash_col_compound", "Compound"),
    }
    st.dataframe(
        recent_entries_table(rhythm, column_names=columns, sentiment_names=sentiment_names(), labels=labels),
        hide_index=True,
    )
    st.caption(
        tr(
            "dash_history_hint",
            "Open the My history tab to see every entry with its full report.",
        )
    )
    render_recommendation_stats(token)
    st.caption(tr("disclaimer", views.DISCLAIMER))