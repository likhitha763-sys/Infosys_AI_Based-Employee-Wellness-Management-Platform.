"""Check the suggestion helpers. Run from the project root:
    python frontend/tests/check_recommendation_helpers.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "frontend"))

import recommendation_helpers as helpers  # noqa: E402

failures = []


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


def main():
    fresh = {"top_emotions": [{"emotion": "sadness", "score": 0.9}, {"emotion": "fear", "score": 0.6}]}
    check("a fresh result gives all its top scores", helpers.scores_for(fresh) == {"sadness": 0.9, "fear": 0.6})
    saved = {"top_emotions": None, "predicted_emotion": "anger", "emotion_confidence": 0.7}
    check("a saved entry gives its main emotion", helpers.scores_for(saved) == {"anger": 0.7})
    check("an entry without an emotion gives nothing", helpers.scores_for({"predicted_emotion": None}) == {})
    check("no confidence gives nothing", helpers.scores_for({"predicted_emotion": "no_clear_emotion", "emotion_confidence": None}) == {})
    check("an empty result gives nothing", helpers.scores_for({}) == {})
    broken = {"top_emotions": [{"emotion": "sadness"}, {"score": 0.4}], "predicted_emotion": "joy", "emotion_confidence": 0.8}
    check("broken score items are skipped, then the main emotion is used", helpers.scores_for(broken) == {"joy": 0.8})
    check("a fresh saved result has its analysis id", helpers.entry_id({"analysis_id": 7}) == 7)
    check("a history entry has its own id", helpers.entry_id({"id": 12}) == 12)
    check("an unsaved result has no id", helpers.entry_id({"analysis_id": None}) is None)
    check("an id of zero is not an id", helpers.entry_id({"id": 0}) is None)
    check("a text id is not an id", helpers.entry_id({"id": "7"}) is None)

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()