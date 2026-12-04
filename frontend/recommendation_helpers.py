"""Small helpers for showing suggestions (no screen code, so they can be tested)."""


def scores_for(result):
    """The emotion scores to base suggestions on.

    A fresh result carries its top scores. A saved entry opened from the history
    only has its main emotion and that emotion's confidence.
    """
    top = result.get("top_emotions")
    if top:
        scores = {}
        for item in top:
            try:
                scores[str(item["emotion"])] = float(item["score"])
            except (KeyError, TypeError, ValueError):
                continue
        if scores:
            return scores

    emotion = result.get("predicted_emotion")
    confidence = result.get("emotion_confidence")
    if emotion and confidence is not None:
        try:
            return {str(emotion): float(confidence)}
        except (TypeError, ValueError):
            return {}
    return {}


def entry_id(result):
    """The saved entry's id, or None when the entry was not saved."""
    value = result.get("analysis_id") or result.get("id")
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None