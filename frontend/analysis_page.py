"""The logged-in page: analyze text, upload files, and see saved history.

This file only handles the user interface. Sentiment analysis and saving are
done by the FastAPI backend. Uploaded files are only read as text; their
contents are never executed.
"""
from datetime import date

import goal_helpers

import io
import json

import pandas as pd
import streamlit as st

import api_client
import charts
import model_performance_page
import dashboard_page
import views

import localization
import recommendation_helpers
import screen_time_page
import screen_time_tracker

MAX_TEXT_LENGTH = 10_000  # characters per entry (must match the backend)
MAX_FILE_SIZE_MB = 2
HISTORY_PAGE_SIZE = 10
FINETUNED_THRESHOLD = 0.70  # decision threshold chosen on the validation set (Milestone 2)

MENU_PAGES = [
    "Dashboard",
    "Wellness Check-in",
    "Model Performance",
    "Wellness Goals",
    "Wellness Resources",
    "My History",
    "Screen Time",
    "Privacy & Data",
]

# The English name is the page's internal key (it decides which page opens).
# The key on the right looks up its translated label.
MENU_KEYS = {
    "Dashboard": "menu_dashboard",
    "Wellness Check-in": "menu_checkin",
    "Model Performance": "menu_model_performance",
    "Wellness Goals": "menu_goals",
    "Wellness Resources": "menu_resources",
    "My History": "menu_history",
    "Screen Time": "menu_screen_time",
    "Privacy & Data": "menu_privacy",
}

# Which part of the app the screen-time tracker credits for each page.
ACTIVITY_BY_MENU = {
    "Dashboard": "dashboard",
    "Wellness Check-in": "journal",
    "Wellness Goals": "goals",
}


def menu_label(page):
    """The menu entry as the user should read it, in their language."""
    return localization.tr(MENU_KEYS.get(page, ""), page)

SAFETY_MESSAGE = (
    "**This text may describe thoughts of harming yourself.** MoodMentor is a "
    "text-analysis tool, not a counsellor, and it cannot help in a crisis. "
    "If you are in immediate danger, call your local emergency number now "
    "(112 in India). You can also talk to someone free of charge at any hour: "
    "in India, call Tele-MANAS on **14416** (or 1-800-891-4416). If you are "
    "somewhere else, please contact your local crisis line. Telling someone you "
    "trust how you feel can help too. You do not have to go through this alone."
)

def screen(key, default, **values):
    """Text in the user's language. Falls back to the English default."""
    return localization.trf(key, default, **values)


def safety_message():
    """The urgent-help message in the user's language."""
    return screen("ci_safety_message", SAFETY_MESSAGE)


def active_labels():
    """Emotion names and chart words in the user's language (None for English, so English is unchanged)."""
    if localization.current_language() == "en":
        return None
    return dashboard_page.chart_labels()

# Column names that usually hold the text in a CSV file.
TEXT_COLUMN_HINTS = {
    "text", "entry", "message", "content", "journal", "comment",
    "review", "body", "sentence", "note", "description",
}


def get_token():
    """The login token stored for this browser session."""
    return st.session_state.get("token")

def has_consent():
    """True once the user has ticked the consent box this session."""
    return bool(st.session_state.get("consent"))


def saving_enabled():
    """True unless the user switched saving off."""
    return bool(st.session_state.get("save_results", True))


def render_consent():
    """The consent and saving choices, shown at the top of every page."""
    with st.expander("Consent and saving choices", expanded=not has_consent()):
        st.checkbox(
            "I understand that MoodMentor is not a diagnosis or clinical assessment, and "
            "I agree to my text being analysed by the sentiment and emotion models.",
            key="consent",
        )
        st.checkbox(
            "Save my results to my account history (untick to analyse without saving).",
            value=True,
            key="save_results",
        )
    if not has_consent():
        st.info("Please tick the first box under 'Consent and saving choices' to start analysing text.")


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def validate_text(text):
    """Return an error message if the text is not acceptable, otherwise None."""
    if not text or not text.strip():
        return "Please enter some text before analyzing."
    if len(text) > MAX_TEXT_LENGTH:
        return f"Text is too long. Please keep it under {MAX_TEXT_LENGTH:,} characters."
    return None

def localized_error(message):
    """Translate the fixed error messages returned by validate_text."""
    if message == "Please enter some text before analyzing.":
        return screen("ci_err_empty", message)
    if message == f"Text is too long. Please keep it under {MAX_TEXT_LENGTH:,} characters.":
        return screen("ci_err_too_long", message, limit=f"{MAX_TEXT_LENGTH:,}")
    return message

# ---------------------------------------------------------------------------
# Reading uploaded files (read as text only, never executed)
# ---------------------------------------------------------------------------


def read_upload(uploaded_file, extension):
    """Basic checks shared by TXT and CSV uploads. Returns (bytes, error)."""
    if not uploaded_file.name.lower().endswith(extension):
        return None, f"Unsupported file type. Please upload a {extension} file."
    if uploaded_file.size == 0:
        return None, "The file is empty."
    if uploaded_file.size > MAX_FILE_SIZE_MB * 1024 * 1024:
        return None, f"The file is too large. The maximum size is {MAX_FILE_SIZE_MB} MB."

    data = uploaded_file.getvalue()
    if b"\x00" in data:
        return None, "This does not look like a plain-text file."
    return data, None


def decode_text(data):
    """Decode bytes as UTF-8, falling back to Windows-1252. None if both fail."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return None


def read_txt_entries(data, one_entry_per_line):
    """Return (list_of_entries, error) for a TXT file."""
    text = decode_text(data)
    if text is None:
        return None, "The file could not be read as text. Please save it as UTF-8."
    if not text.strip():
        return None, "The TXT file contains no text."
    return (text.splitlines() if one_entry_per_line else [text]), None


def read_csv_table(data):
    """Return (DataFrame, error) for a CSV file."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            table = pd.read_csv(
                io.BytesIO(data), dtype=str, keep_default_na=False, encoding=encoding
            )
            break
        except UnicodeDecodeError:
            continue
        except pd.errors.EmptyDataError:
            return None, "The CSV file is empty."
        except pd.errors.ParserError:
            return None, "The CSV file is malformed and could not be read. Please check its format."
        except Exception:
            return None, "The CSV file could not be read. Please check that it is a valid CSV file."
    else:
        return None, "The CSV file could not be decoded. Please save it as UTF-8."

    if table.empty:
        return None, "The CSV file has column headers but no data rows."
    table.columns = [str(column) for column in table.columns]
    return table, None


def column_has_text(series):
    """True if the column has non-blank values that are not all numbers."""
    values = series.str.strip()
    values = values[values != ""]
    if values.empty:
        return False
    return not pd.to_numeric(values, errors="coerce").notna().all()


def guess_text_column(table, columns):
    """Pick the most likely text column: by name, else the longest text."""
    for column in columns:
        if column.strip().lower() in TEXT_COLUMN_HINTS:
            return column
    return max(columns, key=lambda column: table[column].str.len().mean())


def prepare_entries(raw_entries):
    """Strip entries and drop blank or too-long ones.

    Returns (entries, blank_count, too_long_count).
    """
    entries, blank, too_long = [], 0, 0
    for raw in raw_entries:
        entry = raw.strip()
        if not entry:
            blank += 1
        elif len(entry) > MAX_TEXT_LENGTH:
            too_long += 1
        else:
            entries.append(entry)
    return entries, blank, too_long


# ---------------------------------------------------------------------------
# Report wording and display
# ---------------------------------------------------------------------------


def _plain(key, default, **values):
    """Stand-in used when no translator is given: the English default text."""
    return default.format(**values) if values else default


def build_report(result, say=None):
    """Write a plain-language explanation of one result.

    Returns a list of sentences. The label itself always comes from the backend;
    this only describes it. say(key, default) looks the sentence up in the user's
    language. Without it, the English default is used.
    """
    say = say or _plain
    label = result["sentiment"]
    strength = abs(result["compound_score"])

    if strength >= 0.6:
        level = "strongly"
    elif strength >= 0.3:
        level = "moderately"
    else:
        level = "mildly"

    if label == "Neutral":
        lines = [
            say(
                "rep_neutral_main",
                "The overall tone of this text is neutral. It contains little "
                "emotional wording, or the positive and negative wording roughly "
                "balance out.",
            )
        ]
        if strength >= 0.03:
            lines.append(
                say(
                    "rep_neutral_edge",
                    "The score is close to the edge of the neutral range, so a small "
                    "change in wording could tip it either way.",
                )
            )
    else:
        lines = [
            say(
                f"rep_lean_{level}_{label.lower()}",
                f"The overall tone of this text leans {level} {label.lower()}.",
            )
        ]
        if strength < 0.15:
            lines.append(
                say(
                    "rep_weak",
                    "The score is close to the neutral range, so this is only a weak signal.",
                )
            )

    if result["positive_score"] >= 0.15 and result["negative_score"] >= 0.15:
        lines.append(
            say(
                "rep_mixed",
                "The text contains both positive and negative wording, so the "
                "feelings in it may be mixed.",
            )
        )
    if not result["processed_text"].strip():
        lines.append(
            say(
                "rep_empty",
                "The text contains very little ordinary wording (for example only "
                "symbols or numbers), so treat this result with extra caution.",
            )
        )
    return lines

# ---------------------------------------------------------------------------
# Emotion display helpers (text and tables only; no screen code)
# ---------------------------------------------------------------------------


def emotion_text(result, labels=None):
    """The emoji and name of the detected emotion, or 'Not analyzed'."""
    name = result.get("emotion_name")
    if not name:
        return charts.label_text(labels, "ch_not_analyzed", "Not analyzed")
    name = charts.translate_emotion_name(name, labels)
    return f"{result.get('emotion_emoji') or ''} {name}".strip()


def confidence_text(result):
    """The model's confidence as a whole-number percentage, or a dash."""
    confidence = result.get("emotion_confidence")
    return "—" if confidence is None else f"{confidence:.0%}"


def emotion_explanation(result, say=None, labels=None):
    """A plain-language sentence about the emotion result."""
    say = say or _plain
    emotion = result.get("predicted_emotion")
    if emotion is None:
        return result.get("emotion_note") or say(
            "rp_expl_none",
            "No emotion was saved for this entry. Entries analyzed before "
            "emotion detection was added do not have one.",
        )
    if emotion == "no_clear_emotion":
        return say(
            "rp_expl_unclear",
            "The emotion model was not confident about any single emotion for this text.",
        )
    if emotion == "neutral":
        return say(
            "rp_expl_neutral",
            "The emotion model found no strong emotion in this text. "
            "This is a separate result from the sentiment above.",
        )
    return say(
        "rp_expl_guess",
        "The emotion model's best guess for this text is {name}. "
        "This is separate from the sentiment above, and the model can be wrong, "
        "especially on short or unusual text.",
        name=charts.translate_emotion_name(result.get("emotion_name"), labels),
    )


def top_emotions_text(result, say=None, labels=None):
    """The model's top scores as one line, or None when they are not available."""
    say = say or _plain
    top = result.get("top_emotions")
    if not top:
        return None
    names = [readable_label(item["emotion"], labels) if labels else item["emotion"] for item in top]
    scores = ", ".join(f"{name} {item['score']:.2f}" for name, item in zip(names, top))
    return say("rp_top_scores", "Top model scores: {scores}", scores=scores)


def engine_text(result, say=None):
    """Which emotion engine produced this result, in words (None if unknown)."""
    say = say or _plain
    engine = result.get("emotion_engine")
    if engine == "finetuned":
        return say(
            "rp_engine_finetuned",
            "Engine: fine-tuned BERT (MoodMentor, trained on GoEmotions)",
        )
    if engine == "pretrained":
        return say("rp_engine_pretrained", "Engine: pretrained RoBERTa (GoEmotions)")
    return None


def detected_emotions(result):
    """The top emotions that reach the fine-tuned model's threshold."""
    top = result.get("top_emotions") or []
    return [item for item in top if item["score"] >= FINETUNED_THRESHOLD]


def readable_label(label, labels=None):
    """A model label such as 'sadness' as the user should read it."""
    plain = str(label).replace("_", " ")
    if not labels:
        return plain
    key = "emo_happiness" if label == "joy" else "emo_" + str(label)
    return charts.label_text(labels, key, plain)


def render_comparison(result):
    """Show the VADER baseline and the emotion model side by side for one text."""
    top = result.get("top_emotions")
    if not top:
        return
    labels = active_labels()

    st.markdown("#### " + screen("cmp_title", "Baseline vs transformer"))
    left, right = st.columns(2)

    with left:
        st.markdown("**" + screen("cmp_vader_title", "Baseline: VADER") + "**")
        st.write(
            screen(
                "cmp_vader_line",
                "One label for the whole text: **{label}** (compound {score}).",
                label=charts.translate_sentiment(result["sentiment"], labels),
                score=f"{result['compound_score']:+.2f}",
            )
        )
        st.caption(
            screen(
                "cmp_vader_note",
                "VADER counts positive and negative words. It cannot name individual emotions.",
            )
        )

    with right:
        st.markdown("**" + screen("cmp_model_title", "Transformer: emotion model") + "**")
        engine = engine_text(result, screen)
        if engine:
            st.caption(engine)
        if result.get("emotion_engine") == "finetuned":
            found = detected_emotions(result)
            if found:
                names = ", ".join(readable_label(item["emotion"], labels) for item in found)
                st.write(screen("cmp_found", "Emotions found: **{names}**", names=names))
            else:
                st.write(
                    screen(
                        "cmp_none",
                        "No emotion reached the {threshold} confidence threshold, "
                        "so the model is unsure. Its closest guesses are below.",
                        threshold=f"{FINETUNED_THRESHOLD:.0%}",
                    )
                )
        else:
            st.write(
                screen("cmp_guess", "Best guess: **{emotion}**", emotion=emotion_text(result, labels))
            )
        for item in top:
            label = readable_label(item["emotion"], labels)
            score = min(max(float(item["score"]), 0.0), 1.0)
            st.progress(score, text=f"{label}: {score:.0%}")
        st.caption(screen("cmp_top3", "Only the top 3 scores are shown."))

    note = result.get("emotion_note")
    if note and result.get("predicted_emotion"):
        st.warning(note)


def results_table(results):
    """The table for the results of an uploaded file (several entries)."""
    return pd.DataFrame(
        {
            "#": range(1, len(results) + 1),
            "Text": [result["original_text"] for result in results],
            "Emotion": [emotion_text(result) for result in results],
            "Confidence": [confidence_text(result) for result in results],
            "Sentiment": [result["sentiment"] for result in results],
            "Positive": [result["positive_score"] for result in results],
            "Negative": [result["negative_score"] for result in results],
            "Neutral": [result["neutral_score"] for result in results],
            "Compound": [result["compound_score"] for result in results],
        }
    )


def history_table(items, labels=None, column_names=None):
    """The table for one page of saved history."""
    names = {
        "date": "Date", "text": "Text", "emotion": "Emotion",
        "sentiment": "Sentiment", "compound": "Compound",
        **(column_names or {}),
    }
    return pd.DataFrame(
        {
            names["date"]: [format_time(item["created_at"]) for item in items],
            names["text"]: [shorten(item["original_text"]) for item in items],
            names["emotion"]: [emotion_text(item, labels) for item in items],
            names["sentiment"]: [
                charts.translate_sentiment(item["sentiment"], labels) for item in items
            ],
            names["compound"]: [item["compound_score"] for item in items],
        }
    )


def table_columns():
    """The table column names in the user's language."""
    return {
        "date": screen("dash_col_date", "Date"),
        "text": screen("dash_col_text", "Text"),
        "emotion": screen("dash_col_emotion", "Emotion"),
        "sentiment": screen("dash_col_sentiment", "Sentiment"),
        "compound": screen("dash_col_compound", "Compound"),
    }


def render_translation_notice(result, key_prefix):
    """When the entry was translated, say so and show the English version."""
    code = result.get("source_language")
    if localization.current_language() == "en":
        language = LANGUAGE_NAMES.get(code, "another language")
    else:
        language = localization.language_options().get(code) or LANGUAGE_NAMES.get(code, "?")
    st.info(
        screen(
            "ci_tr_notice",
            "Your entry is written in {language}. MoodMentor translated it to English "
            "to read the emotion. Translation can change the meaning, so please check "
            "that the English version below matches what you meant. If it does not, "
            "treat the emotion result as unreliable.",
            language=language,
        )
    )
    st.text_area(
        screen("ci_tr_label", "English translation (this is what was analyzed)"),
        value=result["translated_text"],
        height=120,
        disabled=True,
        key=f"{key_prefix}_translation",
    )
    if result.get("translation_truncated"):
        st.warning(
            screen(
                "ci_tr_truncated",
                "Your entry was long, so only the first part was translated and analyzed.",
            )
        ) 
        
def choose_recommendation(analysis_id, tip_id, decision):
    """Button callback: record that the user accepted or rejected a suggestion."""
    try:
        _, error = api_client.send_recommendation_feedback(
            get_token(), analysis_id, tip_id, decision
        )
    except api_client.SessionExpiredError:
        return  # the next page load asks the user to log in again
    if error:
        st.session_state["rec_error"] = error


def render_recommendations(result, key_prefix):
    """Supportive suggestions for the emotions in one entry, with accept and reject buttons."""
    if result.get("safety_alert"):
        return  # the urgent-help message above is the right response, not self-care tips
    scores = recommendation_helpers.scores_for(result)
    if not scores:
        return

    data, error = api_client.get_recommendations(get_token(), scores)
    if error:
        st.warning(error)
        return

    st.markdown("#### " + screen("rec_title", "Suggestions for you"))
    st.caption(
        screen(
            "rec_intro",
            "These are general self-care ideas based on the emotions found in this entry. "
            "They are not medical advice and not a diagnosis.",
        )
    )
    problem = st.session_state.pop("rec_error", None)
    if problem:
        st.warning(problem)

    items = data["recommendations"]
    if not items:
        if data.get("message"):
            st.info(data["message"])
        return

    analysis_id = recommendation_helpers.entry_id(result)
    choices = {}
    if analysis_id:
        found, _ = api_client.get_recommendation_choices(get_token(), analysis_id)
        choices = (found or {}).get("choices", {})
    else:
        st.caption(
            screen(
                "rec_not_saved",
                "Choices are recorded for saved entries. If this entry was saved, open it "
                "from My History to respond to its suggestions.",
            )
        )

    for item in items:
        with st.container(border=True):
            st.write(item["text"])
            if not analysis_id:
                continue
            decision = choices.get(item["id"])
            accept_column, reject_column, status_column = st.columns([2, 2, 4])
            accept_column.button(
                screen("rec_accept", "I'll try this"),
                key=f"{key_prefix}_accept_{item['id']}",
                type="primary" if decision == "accepted" else "secondary",
                on_click=choose_recommendation,
                args=(analysis_id, item["id"], "accepted"),
            )
            reject_column.button(
                screen("rec_reject", "Not for me"),
                key=f"{key_prefix}_reject_{item['id']}",
                type="primary" if decision == "rejected" else "secondary",
                on_click=choose_recommendation,
                args=(analysis_id, item["id"], "rejected"),
            )
            if decision == "accepted":
                status_column.caption(screen("rec_chosen_accepted", "You chose: I'll try this"))
            elif decision == "rejected":
                status_column.caption(screen("rec_chosen_rejected", "You chose: Not for me"))     


def render_result(result, key_prefix="single"):
    """Show the sentiment report for one analyzed text."""
    labels = active_labels()
    if result.get("safety_alert"):
        st.error(safety_message())
    if result.get("translated_text"):
        render_translation_notice(result, key_prefix)
    st.subheader(screen("ci_rep_title", "Sentiment report"))

    columns = st.columns(5)
    columns[0].metric(
        screen("ch_sentiment", "Sentiment"),
        charts.translate_sentiment(result["sentiment"], labels),
    )
    columns[1].metric(screen("dash_col_compound", "Compound"), f"{result['compound_score']:.4f}")
    columns[2].metric(screen("sent_positive", "Positive"), f"{result['positive_score']:.3f}")
    columns[3].metric(screen("sent_neutral", "Neutral"), f"{result['neutral_score']:.3f}")
    columns[4].metric(screen("sent_negative", "Negative"), f"{result['negative_score']:.3f}")

    for line in build_report(result, screen):
        st.write(line)
    st.caption(
        screen(
            "rp_compound_caption",
            "The compound score summarizes the whole text from -1 (most negative) to "
            "+1 (most positive). Scores of +0.05 or higher count as positive and "
            "-0.05 or lower as negative. The positive, neutral, and negative scores "
            "show the share of the text in each category and add up to about 1.",
        )
    )

    st.markdown("#### " + screen("ci_emotion_title", "Detected emotion"))
    st.caption(
        screen(
            "rp_emotion_caption",
            "The emotion comes from a separate model and is different from the sentiment "
            "above. It works best on English text.",
        )
    )
    emotion_columns = st.columns(3)
    emotion_columns[0].metric(screen("ch_emotion", "Emotion"), emotion_text(result, labels))
    emotion_columns[1].metric(
        screen("ci_m_confidence", "Model confidence"),
        confidence_text(result),
        help=screen(
            "rp_confidence_help",
            "How strongly the model favors this emotion. It is not a guarantee that the emotion is correct.",
        ),
    )
    st.write(emotion_explanation(result, screen, labels))
    scores = top_emotions_text(result, screen, labels)
    if scores:
        st.caption(scores)
    render_comparison(result)
    render_recommendations(result, key_prefix)

    left, right = st.columns(2)
    left.text_area(
        screen("ci_original_label", "Original text"),
        value=result["original_text"],
        height=150,
        disabled=True,
        key=f"{key_prefix}_original",
    )
    right.text_area(
        screen("ci_processed_label", "Processed text (used for display only)"),
        value=result["processed_text"],
        height=150,
        disabled=True,
        key=f"{key_prefix}_processed",
    )
    st.caption(screen("disclaimer", views.DISCLAIMER))

def render_results_table(results, key_prefix):
    """Show a table and summary for several entries, or one full report."""
    if len(results) == 1:
        render_result(results[0], key_prefix=f"{key_prefix}_detail_1")
        return

    st.subheader(f"Results for {len(results)} entries")

    counts = {"Positive": 0, "Neutral": 0, "Negative": 0}
    for result in results:
        counts[result["sentiment"]] += 1
    average = sum(result["compound_score"] for result in results) / len(results)

    columns = st.columns(4)
    columns[0].metric("Positive entries", counts["Positive"])
    columns[1].metric("Neutral entries", counts["Neutral"])
    columns[2].metric("Negative entries", counts["Negative"])
    columns[3].metric("Average compound", f"{average:.3f}")

    if any(result.get("safety_alert") for result in results):
        st.error(safety_message())
    st.dataframe(results_table(results), hide_index=True)
    st.caption(
        "The average compound score is a rough overview only. "
        "Each entry is scored separately."
    )

    chosen = st.selectbox(
        "Show the full report for entry:",
        list(range(1, len(results) + 1)),
        key=f"{key_prefix}_entry",
    )
    render_result(results[chosen - 1], key_prefix=f"{key_prefix}_detail_{chosen}")


# ---------------------------------------------------------------------------
# Text and file tabs
# ---------------------------------------------------------------------------


def show_file_results(state_key, signature):
    """Show stored results, but only if they belong to the current file."""
    stored = st.session_state.get(state_key)
    if not stored or stored["signature"] != signature:
        return
    if stored["blank"]:
        st.info(f"{stored['blank']} blank entries were skipped.")
    if stored["too_long"]:
        st.warning(
            f"{stored['too_long']} entries were skipped because they are longer "
            f"than {MAX_TEXT_LENGTH:,} characters."
        )
    if stored.get("saved", True):
        st.success(f"{len(stored['results'])} results were saved to your history.")
    else:
        st.success(f"{len(stored['results'])} results. Nothing was saved, because saving is switched off.")
    render_results_table(stored["results"], f"{state_key}_{abs(hash(signature))}")


def run_file_analysis(state_key, signature, raw_entries):
    """Send the entries of an uploaded file to the backend and store the results."""
    if not has_consent():
        st.warning("Please tick the consent box at the top of the page before analysing a file.")
        return
    entries, blank, too_long = prepare_entries(raw_entries)
    if not entries:
        st.error("No usable text was found in the file.")
        return

    save = saving_enabled()
    with st.spinner(f"Analyzing {len(entries)} entries..."):
        results, error = api_client.analyze_batch(get_token(), entries, save=save)

    if error:
        st.error(error)
        return

    st.session_state[state_key] = {
        "signature": signature,
        "results": results,
        "blank": blank,
        "too_long": too_long,
        "saved": save,
    }


def render_text_section():
    """Tab 1: text box, Analyze button, and the resulting report."""
    st.subheader(screen("ci_enter_text", "Enter your text"))
    st.write(screen("ci_text_label", "Type or paste a journal entry, message, or paragraph:"))
    text = st.text_area(
        "Journal entry",
        height=200,
        max_chars=MAX_TEXT_LENGTH,
        key="text_input",
        label_visibility="collapsed",
    )
    st.caption(
        screen("ci_text_example", "For example: I am very happy today. Everything is going well!")
    )
    st.caption(
        screen(
            "ci_langs_note",
            "You can write in English, Hindi, Marathi, Telugu, Tamil, Malayalam or Kannada. "
            "Text in an Indian language is translated to English first, on the MoodMentor "
            "server, not by an outside service.",
        )
    )

    if st.button(screen("ci_btn_analyze", "Analyze Sentiment"), type="primary", key="text_button"):
        if not has_consent():
            st.warning(
                screen(
                    "ci_warn_consent",
                    "Please tick the consent box at the top of the page before analysing text.",
                )
            )
            return
        error = validate_text(text)
        if error:
            st.warning(localized_error(error))
            return

        save = saving_enabled()
        with st.spinner(screen("ci_spinner", "Analyzing...")):
            result, api_error = api_client.analyze_text(get_token(), text, save=save)

        if api_error:
            st.error(api_error)
            return
        st.session_state["single_result"] = {"result": result, "saved": save}

    stored = st.session_state.get("single_result")
    if stored:
        if stored["saved"]:
            st.success(
                screen("ci_done_saved", "Analysis complete. The result was saved to your history.")
            )
        else:
            st.success(
                screen(
                    "ci_done_unsaved",
                    "Analysis complete. Nothing was saved, because saving is switched off.",
                )
            )
        shown = stored["result"]
        render_result(shown, key_prefix=f"single_{abs(hash(shown['original_text']))}")


def render_txt_section():
    """Tab 2: upload and analyze a TXT file."""
    st.subheader("Upload a TXT file")
    uploaded = st.file_uploader("Choose a .txt file", type=["txt"], key="txt_file")
    mode = st.radio(
        "How should the file be split?",
        ["Whole file as one entry", "One entry per line"],
        key="txt_mode",
    )
    if uploaded is None:
        st.caption("Upload a file to continue.")
        return

    data, error = read_upload(uploaded, ".txt")
    if error:
        st.error(error)
        return
    entries, error = read_txt_entries(data, mode == "One entry per line")
    if error:
        st.error(error)
        return

    signature = (uploaded.name, uploaded.size, mode)
    if st.button("Analyze TXT file", type="primary", key="txt_button"):
        run_file_analysis("txt_results", signature, entries)
    show_file_results("txt_results", signature)


def render_csv_section():
    """Tab 3: upload a CSV file, choose the text column, and analyze it."""
    st.subheader("Upload a CSV file")
    uploaded = st.file_uploader("Choose a .csv file", type=["csv"], key="csv_file")
    if uploaded is None:
        st.caption("Upload a file to continue. The first row should contain column names.")
        return

    data, error = read_upload(uploaded, ".csv")
    if error:
        st.error(error)
        return
    table, error = read_csv_table(data)
    if error:
        st.error(error)
        return

    st.caption(f"Found {len(table)} rows. Preview of the first rows:")
    st.dataframe(table.head(5), hide_index=True)

    text_columns = [column for column in table.columns if column_has_text(table[column])]
    if not text_columns:
        st.error(
            "No column with text was found in this CSV file. "
            f"Its columns are: {', '.join(table.columns)}. "
            "Each one is either empty or contains only numbers."
        )
        return

    default = guess_text_column(table, text_columns)
    column = st.selectbox(
        "Which column contains the text to analyze?",
        text_columns,
        index=text_columns.index(default),
        key="csv_column",
    )

    signature = (uploaded.name, uploaded.size, column)
    if st.button("Analyze CSV file", type="primary", key="csv_button"):
        run_file_analysis("csv_results", signature, table[column].tolist())
    show_file_results("csv_results", signature)


# ---------------------------------------------------------------------------
# History tab
# ---------------------------------------------------------------------------


def shorten(text, length=80):
    """Collapse whitespace and cut long text for table display."""
    text = " ".join(text.split())
    return text if len(text) <= length else text[: length - 3] + "..."


def format_time(value):
    """Show a stored UTC time in a readable form."""
    try:
        return pd.to_datetime(value, utc=True).strftime("%Y-%m-%d %H:%M UTC")
    except (ValueError, TypeError):
        return str(value)


def change_history_page(step):
    """Button callback: move to the previous or next history page."""
    st.session_state["history_page"] = max(0, st.session_state.get("history_page", 0) + step)


def render_history_section():
    """Tab 4: the user's saved analyses, newest first."""
    st.subheader(screen("hi_title", "Your saved analyses"))
    st.button(screen("hi_refresh", "Refresh history"), key="history_refresh")

    page = st.session_state.get("history_page", 0)
    data, error = api_client.get_history(
        get_token(), HISTORY_PAGE_SIZE, page * HISTORY_PAGE_SIZE
    )
    if error:
        st.error(error)
        return

    total, items = data["total"], data["items"]
    if total == 0:
        st.info(
            screen(
                "hi_none",
                "You have no saved analyses yet. Analyze some text and it will appear here.",
            )
        )
        return
    if not items:  # the page number is past the end
        st.session_state["history_page"] = 0
        st.rerun()

    st.dataframe(history_table(items, active_labels(), table_columns()), hide_index=True)

    last_page = (total - 1) // HISTORY_PAGE_SIZE
    previous_column, label_column, next_column = st.columns([1, 2, 1])
    previous_column.button(
        screen("hi_prev", "Previous"), key="history_previous", on_click=change_history_page,
        args=(-1,), disabled=page == 0,
    )
    label_column.caption(
        screen(
            "hi_page", "Page {page} of {last} ({total} saved analyses)",
            page=page + 1, last=last_page + 1, total=total,
        )
    )
    next_column.button(
        screen("hi_next", "Next"), key="history_next", on_click=change_history_page,
        args=(1,), disabled=page >= last_page,
    )

    chosen = st.selectbox(
        screen("hi_select", "Show the full report for:"),
        list(range(len(items))),
        format_func=lambda index: (
            f"{format_time(items[index]['created_at'])}  |  "
            f"{shorten(items[index]['original_text'], 50)}"
        ),
        key=f"history_select_{page}",
    )
    render_result(items[chosen], key_prefix=f"history_{items[chosen]['id']}")


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------

def render_privacy_section():
    """Tab: download or delete the user's saved data."""
    st.subheader(screen("pv_title", "Your data and privacy"))
    st.write(
        screen(
            "pv_intro",
            "When saving is switched on, MoodMentor stores your text, its sentiment scores, "
            "and the detected emotion with its confidence in your account. The emotion result "
            "is an estimate, not a diagnosis. You can download or delete your saved analyses here.",
        )
    )

    st.markdown("#### " + screen("pv_dl_title", "Download my data"))
    if st.button(screen("pv_btn_prepare", "Prepare my data export"), key="export_prepare"):
        data, error = api_client.export_history(get_token())
        if error:
            st.error(error)
        else:
            st.session_state["export_json"] = json.dumps(
                data["items"], indent=2, ensure_ascii=False
            )
            st.session_state["export_count"] = data["total"]
    if st.session_state.get("export_json"):
        st.download_button(
            screen(
                "pv_btn_download", "Download {count} saved analyses (JSON)",
                count=st.session_state["export_count"],
            ),
            data=st.session_state["export_json"],
            file_name="moodmentor_my_data.json",
            mime="application/json",
            key="export_download",
        )

    st.markdown("#### " + screen("pv_del_title", "Delete my saved analyses"))
    st.caption(
        screen(
            "pv_del_caption",
            "This permanently removes every saved analysis from your account and cannot be "
            "undone. Your account itself is not deleted.",
        )
    )
    confirmed = st.checkbox(
        screen("gl_confirm", "I understand this cannot be undone."), key="delete_confirm"
    )
    if st.button(
        screen("pv_btn_delete", "Delete all my saved analyses"),
        key="delete_button", disabled=not confirmed,
    ):
        data, error = api_client.delete_history(get_token())
        if error:
            st.error(error)
        else:
            for key in ("txt_results", "csv_results", "single_result", "export_json", "export_count"):
                st.session_state.pop(key, None)
            st.session_state["history_page"] = 0
            st.success(screen("pv_deleted", "Deleted {count} saved analyses.", count=data["deleted"]))


def render_checkin():
    """Page: type text or upload a file to analyse."""
    st.title(menu_label("Wellness Check-in"))
    st.write(screen("ci_intro", "Describe how you feel, or upload entries from a TXT or CSV file."))
    text_tab, txt_tab, csv_tab = st.tabs(
        [
            screen("ci_tab_text", "Type text"),
            screen("ci_tab_txt", "Upload TXT"),
            screen("ci_tab_csv", "Upload CSV"),
        ]
    )
    with text_tab:
        render_text_section()
    with txt_tab:
        render_txt_section()
    with csv_tab:
        render_csv_section()


def render_emotion_analytics():
    """Page: compare the VADER baseline with the emotion model on one text."""
    st.title("Emotion Analytics")
    st.write(
        "Compare the baseline (VADER) with the fine-tuned transformer on one text. "
        "VADER gives one overall label. The transformer can report several emotions, "
        "each with a confidence."
    )
    text = st.text_area(
        "Enter a sentence or a short paragraph:",
        height=150,
        max_chars=MAX_TEXT_LENGTH,
        placeholder="For example: I'm excited about the trip but also really nervous.",
        key="analytics_input",
    )
    if st.button("Compare", type="primary", key="analytics_button"):
        if not has_consent():
            st.warning("Please tick the consent box at the top of the page first.")
            return
        error = validate_text(text)
        if error:
            st.warning(error)
            return

        save = saving_enabled()
        with st.spinner("Analyzing..."):
            result, api_error = api_client.analyze_text(get_token(), text, save=save)
        if api_error:
            st.error(api_error)
            return

        if result.get("safety_alert"):
            st.error(SAFETY_MESSAGE)
        if result.get("translated_text"):
            render_translation_notice(result, "analytics")
        if result.get("top_emotions"):
            render_comparison(result)
        else:
            st.info(result.get("emotion_note") or "Emotion detection is not available right now.")
        st.caption(
            "Saved to your history." if save else "Nothing was saved, because saving is switched off."
        )
        st.caption(views.DISCLAIMER)

def render_goals_section():
    """Page: set wellness goals, tick them off, and delete them."""
    st.title(menu_label("Wellness Goals"))
    st.write(
        screen(
            "gl_intro",
            "Set small, specific goals for your well-being and tick them off as you go.",
        )
    )

    with st.form("goal_form", clear_on_submit=True):
        title = st.text_input(
            screen("gl_new_label", "New goal"),
            max_chars=200,
            placeholder=screen("gl_new_placeholder", "For example: Walk for 10 minutes every day"),
            key="goal_title_input",
        )
        target = st.date_input(
            screen("gl_target_label", "Target date (optional)"),
            value=None, min_value=date.today(), key="goal_target_input",
        )
        submitted = st.form_submit_button(screen("gl_btn_add", "Add goal"))
    if submitted:
        if not title.strip():
            st.warning(screen("gl_warn_empty", "Please type a goal first."))
        else:
            _, add_error = api_client.add_goal(get_token(), title.strip(), target)
            if add_error:
                st.error(add_error)
            else:
                st.success(screen("gl_added", "Goal added."))

    data, error = api_client.get_goals(get_token())
    if error:
        st.error(error)
        return
    goals = data["items"]
    if not goals:
        st.info(screen("gl_none", "You have no goals yet. Add your first one above."))
        return

    done, total = goal_helpers.progress_counts(goals)
    st.progress(
        done / total,
        text=screen("gl_progress", "{done} of {total} goals completed", done=done, total=total),
    )

    for goal in goals:
        goal_id = goal["id"]
        columns = st.columns([1, 6, 3, 2])
        checked = columns[0].checkbox(
            screen("gl_done", "Done"), value=goal["completed"], key=f"goal_done_{goal_id}",
            label_visibility="collapsed",
        )
        if checked != goal["completed"]:
            _, update_error = api_client.set_goal_completed(get_token(), goal_id, checked)
            if update_error:
                st.error(update_error)
            else:
                st.rerun()

        text = goal_helpers.escape_markdown(goal["title"])
        columns[1].markdown(f"~~{text}~~" if goal["completed"] else text)
        note = goal_helpers.goal_due_text(goal)
        if note:
            columns[2].caption(note)

        if columns[3].button(screen("gl_btn_delete", "Delete"), key=f"goal_delete_{goal_id}"):
            _, delete_error = api_client.delete_goal(get_token(), goal_id)
            if delete_error:
                st.error(delete_error)
            else:
                st.rerun()

    st.markdown("#### " + screen("gl_del_all_title", "Delete all my goals"))
    confirmed = st.checkbox(
        screen("gl_confirm", "I understand this cannot be undone."), key="goals_delete_confirm"
    )
    if st.button(
        screen("gl_btn_del_all", "Delete all my goals"),
        key="goals_delete_all", disabled=not confirmed,
    ):
        _, delete_error = api_client.delete_all_goals(get_token())
        if delete_error:
            st.error(delete_error)
        else:
            st.rerun()


def render_resources_section():
    """Page: self-care guides and help contacts (fixed content from the backend)."""
    st.title(menu_label("Wellness Resources"))
    data, error = api_client.get_resources(get_token())
    if error:
        st.error(error)
        return

    st.info(data["disclaimer"])

    categories = list(dict.fromkeys(item["category"] for item in data["items"]))
    for category in categories:
        st.subheader(category)
        for item in data["items"]:
            if item["category"] != category:
                continue
            with st.expander(item["title"]):
                st.write(item["summary"])
                for number, step in enumerate(item["steps"], start=1):
                    st.write(f"{number}. {step}")

    st.subheader(screen("rs_help_title", "Need to talk to someone now?"))
    for contact in data["help_contacts"]:
        st.markdown(f"**{contact['name']}**: {contact['contact']}  \n{contact['note']}")

def render_dashboard():
    """The page shown to logged-in users: a sidebar menu picks the section."""
    user = st.session_state.get("user", {})

    # The radio's own label stays fixed and hidden: a label that changes with the
    # language could make Streamlit treat it as a new widget and reset the choice.
    st.sidebar.caption(localization.tr("menu_label", "Menu"))
    choice = st.sidebar.radio(
        "Menu",
        MENU_PAGES,
        key="menu_page",
        format_func=menu_label,
        label_visibility="collapsed",
    )
    screen_time_tracker.set_activity(ACTIVITY_BY_MENU.get(choice, "other"))

    render_consent()

    if choice == "Dashboard":
        st.title(
            localization.trf("welcome_user", "Welcome, {name}", name=user.get("full_name", ""))
        )
        dashboard_page.render_mood_dashboard()
    elif choice == "Wellness Check-in":
        render_checkin()
    elif choice == "Model Performance":
        model_performance_page.render_model_performance()
    elif choice == "Wellness Goals":
        render_goals_section()
    elif choice == "Wellness Resources":
        render_resources_section()
    elif choice == "My History":
        st.title(menu_label("My History"))
        render_history_section()
    elif choice == "Screen Time":
        screen_time_page.render_screen_time()
    else:
        st.title(menu_label("Privacy & Data"))
        render_privacy_section()