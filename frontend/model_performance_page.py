"""Model performance page: F1, accuracy, precision, recall and confusion matrices.

Reads frontend/model_metrics.json (made by `python -m ml.make_frontend_metrics`).
Nothing is calculated live: these are the saved results of the offline evaluation.
Screen text goes through txt(), so it follows the language the user chose.
"""

import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from localization import tr, trf

DATA_FILE = Path(__file__).resolve().parent / "model_metrics.json"

# The English wording. It is the fallback on screen, and the source for the language
# files (backend/tools/add_step28_texts.py reads this dictionary).
TEXTS = {
    "mp_intro": "Saved results of the offline evaluation. These numbers are not recalculated here, and they are not a clinical assessment.",
    "mp_no_metrics": "No saved metrics were found. Run `python -m ml.make_frontend_metrics` from the project folder to create them.",
    "mp_model_label": "Model",
    "mp_targets_title": "Planned targets and results",
    "mp_targets_note": "Results are reported as measured. No target was changed to fit the numbers.",
    "mp_show_for": "Show results for",
    "mp_sec_goemotions": "GoEmotions (28 emotions)",
    "mp_sec_semeval": "SemEval-2018 tweets",
    "mp_sec_isear": "ISEAR (held out)",
    "mp_col_measure": "Measure",
    "mp_col_target": "Planned target",
    "mp_col_result": "Result",
    "mp_col_status": "Status",
    "mp_status_reached": "Reached",
    "mp_status_not": "Not reached",
    "mp_na": "n/a",
    "mp_t_f1": "Macro F1 on the GoEmotions validation set",
    "mp_t_polarity": "Polarity accuracy on the SemEval binary test set",
    "mp_ge_title": "GoEmotions test set (28 emotions, multi-label)",
    "mp_ge_none": "No GoEmotions test metrics were saved for this model.",
    "mp_ge_caption": "{n} test comments. One decision threshold ({threshold}) was chosen on the validation set only.",
    "mp_m_macro_f1": "Macro F1",
    "mp_m_macro_p": "Macro precision",
    "mp_m_macro_r": "Macro recall",
    "mp_m_micro_f1": "Micro F1",
    "mp_m_label_acc": "Accuracy per yes/no decision",
    "mp_m_exact": "Exact match (all 28 decisions right)",
    "mp_ge_acc_note": "Accuracy looks high because most of the 28 decisions for any text are an easy 'this emotion is absent'. Macro F1 gives every emotion equal weight, so weak results on rare emotions show up there.",
    "mp_by_view": "Results by label grouping",
    "mp_col_view": "View",
    "mp_per_emotion": "Per-emotion results",
    "mp_col_class": "Class",
    "mp_col_precision": "Precision",
    "mp_col_recall": "Recall",
    "mp_col_support": "Support",
    "mp_rare_note": "Emotions with very few test examples (such as grief, relief and pride) have unreliable scores.",
    "mp_conf_pick": "Show the confusion matrix for one emotion:",
    "mp_cm_label_title": "Confusion matrix: {label}",
    "mp_absent": "Emotion absent",
    "mp_present": "Emotion present",
    "mp_not_predicted": "Not predicted",
    "mp_predicted": "Predicted",
    "mp_actual": "Actual",
    "mp_model_said": "Model said",
    "mp_count": "Count",
    "mp_se_title": "SemEval-2018 tweets: positive or negative",
    "mp_se_none": "No SemEval results were saved for this model.",
    "mp_se_note": "Neutral tweets are excluded. Never used for training or tuning.",
    "mp_m_accuracy": "Accuracy",
    "mp_vader": "VADER (baseline)",
    "mp_vader_none": "No VADER baseline results were saved.",
    "mp_cm_title": "Confusion matrix",
    "mp_isear_title": "ISEAR: long first-person reports (held out)",
    "mp_isear_none": "No ISEAR results were saved for this model.",
    "mp_isear_caption": "{n} rows with a direct label match (joy, fear, anger, sadness, disgust). The model's single prediction is its top-scoring label out of 28.",
    "mp_m_macro5": "Macro F1 (5 classes)",
    "mp_m_other": "Predicted a different emotion",
    "mp_isear_actual": "Actual ISEAR emotion",
    "mp_isear_pred": "Model's top prediction",
    "mp_isear_note": "ISEAR is very different from the Reddit comments the model was trained on, and the model often answers 'neutral'. Low scores here show a domain shift, not a broken model.",
}


def txt(key, **values):
    """A page text in the user's language (the English wording above is the fallback)."""
    if values:
        return trf(key, TEXTS[key], **values)
    return tr(key, TEXTS[key])


def load_metrics():
    """The saved metrics, or None if the file is missing or unreadable."""
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def pct(value, na="n/a"):
    return na if value is None else f"{100 * value:.1f}%"


def num(value, na="n/a"):
    return na if value is None else f"{value:.3f}"


def heatmap(matrix, rows, columns, title, row_title, column_title, hover_words=None):
    """A confusion matrix: counts, with actual classes in rows."""
    words = {"actual": "Actual", "predicted": "Predicted", "count": "Count", **(hover_words or {})}
    figure = go.Figure(
        go.Heatmap(
            z=matrix,
            x=columns,
            y=rows,
            text=[[str(v) for v in row] for row in matrix],
            texttemplate="%{text}",
            colorscale="Blues",
            showscale=False,
            hovertemplate=(
                f"{words['actual']}: %{{y}}<br>{words['predicted']}: %{{x}}"
                f"<br>{words['count']}: %{{z}}<extra></extra>"
            ),
        )
    )
    figure.update_layout(
        title=title,
        xaxis_title=column_title,
        yaxis_title=row_title,
        yaxis={"autorange": "reversed"},
        margin={"l": 10, "r": 10, "t": 50, "b": 10},
        height=380,
    )
    return figure


def per_class_table(per_class, names=None):
    names = {
        "class": "Class", "precision": "Precision", "recall": "Recall",
        "f1": "F1", "support": "Support", **(names or {}),
    }
    rows = [
        {names["class"]: name, names["precision"]: round(v["precision"], 3),
         names["recall"]: round(v["recall"], 3), names["f1"]: round(v["f1"], 3),
         names["support"]: v["support"]}
        for name, v in per_class.items()
    ]
    return pd.DataFrame(rows)


def table_names():
    """The per-class table column names in the user's language."""
    return {
        "class": txt("mp_col_class"), "precision": txt("mp_col_precision"),
        "recall": txt("mp_col_recall"), "f1": "F1", "support": txt("mp_col_support"),
    }


def hover_words():
    """The words shown when hovering over a confusion matrix, in the user's language."""
    return {"actual": txt("mp_actual"), "predicted": txt("mp_predicted"), "count": txt("mp_count")}


def class_names():
    """'negative' and 'positive' in the user's language (the same as before in English)."""
    return [tr("sent_negative", "Negative").lower(), tr("sent_positive", "Positive").lower()]


def render_targets(metrics, entry):
    targets = metrics.get("targets", {})
    semeval = entry.get("semeval") or {}
    na = txt("mp_na")
    checks = [
        (txt("mp_t_f1"), targets.get("goemotions_validation_macro_f1"), entry.get("validation_macro_f1")),
        (txt("mp_t_polarity"), targets.get("semeval_polarity_accuracy"), semeval.get("accuracy")),
    ]
    rows = []
    for measure, target, actual in checks:
        if target is None or actual is None:
            status = na
        else:
            status = txt("mp_status_reached") if actual >= target else txt("mp_status_not")
        rows.append(
            {
                txt("mp_col_measure"): measure,
                txt("mp_col_target"): pct(target, na),
                txt("mp_col_result"): pct(actual, na),
                txt("mp_col_status"): status,
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True)


def render_goemotions(key, entry):
    st.markdown("#### " + txt("mp_ge_title"))
    full = entry.get("goemotions")
    if not full:
        st.info(txt("mp_ge_none"))
        return
    st.caption(txt("mp_ge_caption", n=f"{full['n_test']:,}", threshold=full["threshold"]))
    na = txt("mp_na")
    first = st.columns(3)
    first[0].metric(txt("mp_m_macro_f1"), num(full["macro"]["f1"], na))
    first[1].metric(txt("mp_m_macro_p"), num(full["macro"]["precision"], na))
    first[2].metric(txt("mp_m_macro_r"), num(full["macro"]["recall"], na))
    second = st.columns(3)
    second[0].metric(txt("mp_m_micro_f1"), num(full["micro"]["f1"], na))
    second[1].metric(txt("mp_m_label_acc"), pct(full["label_wise_accuracy"], na))
    second[2].metric(txt("mp_m_exact"), pct(full["exact_match_accuracy"], na))
    st.caption(txt("mp_ge_acc_note"))

    views = entry.get("goemotions_views") or []
    if views:
        st.markdown("**" + txt("mp_by_view") + "**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        txt("mp_col_view"): v["view"],
                        txt("mp_m_macro_f1"): round(v["macro_f1"], 3),
                        txt("mp_m_micro_f1"): round(v["micro_f1"], 3),
                    }
                    for v in views
                ]
            ),
            hide_index=True,
        )

    st.markdown("**" + txt("mp_per_emotion") + "**")
    names = table_names()
    table = per_class_table(full["per_label"], names).sort_values(names["f1"], ascending=False)
    st.dataframe(table, hide_index=True, height=35 * (len(table) + 1) + 3)
    st.caption(txt("mp_rare_note"))

    confusion = entry.get("goemotions_label_confusion")
    if confusion:
        label = st.selectbox(txt("mp_conf_pick"), list(confusion), key=f"perf_label_{key}")
        c = confusion[label]
        st.plotly_chart(
            heatmap(
                [[c["tn"], c["fp"]], [c["fn"], c["tp"]]],
                [txt("mp_absent"), txt("mp_present")],
                [txt("mp_not_predicted"), txt("mp_predicted")],
                txt("mp_cm_label_title", label=label),
                txt("mp_actual"), txt("mp_model_said"),
                hover_words(),
            ),
            key=f"perf_label_fig_{key}_{label}",
        )


def render_semeval(key, entry, vader):
    st.markdown("#### " + txt("mp_se_title"))
    semeval = entry.get("semeval")
    if not semeval:
        st.info(txt("mp_se_none"))
        return
    st.caption(txt("mp_se_note"))
    na = txt("mp_na")
    names = table_names()
    classes = class_names()
    left, right = st.columns(2)
    with left:
        st.markdown(f"**{entry['title']}**")
        metric_columns = st.columns(2)
        metric_columns[0].metric(txt("mp_m_accuracy"), pct(semeval["accuracy"], na))
        metric_columns[1].metric(txt("mp_m_macro_f1"), num(semeval["macro_f1"], na))
        st.dataframe(per_class_table(semeval["per_class"], names), hide_index=True)
        if semeval.get("confusion_matrix"):
            st.plotly_chart(
                heatmap(semeval["confusion_matrix"], classes, classes, txt("mp_cm_title"),
                        txt("mp_actual"), txt("mp_predicted"), hover_words()),
                key=f"perf_semeval_{key}",
            )
    with right:
        st.markdown("**" + txt("mp_vader") + "**")
        if vader:
            metric_columns = st.columns(2)
            metric_columns[0].metric(txt("mp_m_accuracy"), pct(vader["accuracy"], na))
            metric_columns[1].metric(txt("mp_m_macro_f1"), num(vader["macro_f1"], na))
            st.dataframe(per_class_table(vader["per_class"], names), hide_index=True)
            if vader.get("confusion_matrix"):
                st.plotly_chart(
                    heatmap(vader["confusion_matrix"], classes, classes, txt("mp_cm_title"),
                            txt("mp_actual"), txt("mp_predicted"), hover_words()),
                    key=f"perf_vader_{key}",
                )
        else:
            st.info(txt("mp_vader_none"))


def render_isear(key, entry):
    st.markdown("#### " + txt("mp_isear_title"))
    isear = entry.get("isear")
    if not isear:
        st.info(txt("mp_isear_none"))
        return
    st.caption(txt("mp_isear_caption", n=f"{isear['n']:,}"))
    na = txt("mp_na")
    cols = st.columns(3)
    cols[0].metric(txt("mp_m_accuracy"), pct(isear["accuracy"], na))
    cols[1].metric(txt("mp_m_macro5"), num(isear["macro_f1_5_classes"], na))
    cols[2].metric(txt("mp_m_other"), pct(isear["predicted_outside_5_classes_share"], na))
    st.dataframe(per_class_table(isear["per_class"], table_names()), hide_index=True)
    confusion = entry.get("isear_confusion")
    if confusion:
        st.plotly_chart(
            heatmap(confusion["matrix"], confusion["rows"], confusion["columns"],
                    txt("mp_cm_title"), txt("mp_isear_actual"), txt("mp_isear_pred"),
                    hover_words()),
            key=f"perf_isear_{key}",
        )
    st.caption(txt("mp_isear_note"))


def render_model_performance():
    """The page: saved evaluation results for each model."""
    st.title(tr("menu_model_performance", "Model Performance"))
    st.write(txt("mp_intro"))
    metrics = load_metrics()
    if not metrics or not metrics.get("models"):
        st.warning(txt("mp_no_metrics"))
        return

    models = metrics["models"]
    key = st.radio(
        txt("mp_model_label"), list(models), format_func=lambda k: models[k]["title"],
        horizontal=True, key="perf_model",
    )
    entry = models[key]

    st.markdown("#### " + txt("mp_targets_title"))
    render_targets(metrics, entry)
    st.caption(txt("mp_targets_note"))

    # The options are fixed codes, so the choice never depends on the translated label.
    sections = {
        "goemotions": txt("mp_sec_goemotions"),
        "semeval": txt("mp_sec_semeval"),
        "isear": txt("mp_sec_isear"),
    }
    section = st.radio(
        txt("mp_show_for"), list(sections), format_func=lambda name: sections[name],
        horizontal=True, key="perf_section_v2",
    )
    if section == "goemotions":
        render_goemotions(key, entry)
    elif section == "semeval":
        render_semeval(key, entry, metrics.get("vader"))
    else:
        render_isear(key, entry)