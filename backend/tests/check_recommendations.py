"""Check the recommendation engine with hand-worked examples.

Run from the project root:
    python backend/tests/check_recommendations.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app import i18n
from backend.app import recommendations as recs

failures = []

GO_EMOTIONS = [
    "admiration", "amusement", "anger", "annoyance", "approval", "caring",
    "confusion", "curiosity", "desire", "disappointment", "disgust",
    "embarrassment", "excitement", "fear", "gratitude", "grief", "joy", "love",
    "nervousness", "optimism", "pride", "realization", "relief", "remorse",
    "sadness", "surprise",
]


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


def ids(result):
    return [item["id"] for item in result["recommendations"]]


def main():
    english_neutral = recs.text_for("neutral_message", "en")

    # --- One emotion ---
    result = recs.recommend({"sadness": 0.82})
    check("one emotion gives its first two tips", ids(result) == ["rec_sadness_1", "rec_sadness_2"])
    check("suggestions are in English by default", result["recommendations"][0]["text"] == recs.text_for("rec_sadness_1", "en"))
    check("there is no neutral message when tips are shown", result["message"] is None)
    first = result["recommendations"][0]
    check("emotion and confidence are returned", (first["emotion"], first["confidence"]) == ("sadness", 0.82))

    # --- The 0.50 threshold ---
    check("a score of exactly 0.50 counts", ids(recs.recommend({"sadness": 0.50})) != [])
    below = recs.recommend({"sadness": 0.4999, "anger": 0.3})
    check("0.4999 does not count", below["recommendations"] == [])
    check("nothing over the threshold gives the neutral message", below["message"] == english_neutral)

    # --- No duplicates ---
    same_family = recs.recommend({"anger": 0.7, "annoyance": 0.6, "disgust": 0.55})
    check("related emotions share one set of tips", ids(same_family) == ["rec_anger_1", "rec_anger_2"])
    check("no tip appears twice", len(ids(same_family)) == len(set(ids(same_family))))

    # --- Several emotions ---
    two = recs.recommend({"fear": 0.6, "sadness": 0.9})
    check("the strongest category comes first", ids(two) == ["rec_sadness_1", "rec_sadness_2", "rec_fear_1"])
    three = recs.recommend({"sadness": 0.9, "fear": 0.8, "joy": 0.7})
    check("three categories give 2 + 1 + 1 tips", ids(three) == ["rec_sadness_1", "rec_sadness_2", "rec_fear_1", "rec_joy_1"])
    four = recs.recommend({"sadness": 0.9, "fear": 0.8, "joy": 0.7, "anger": 0.6})
    check("never more than 4 suggestions", len(ids(four)) == recs.MAX_RECOMMENDATIONS)
    mixed = recs.recommend({"surprise": 0.9, "joy": 0.7})
    check("a category with one tip works", ids(mixed) == ["rec_reflect_1", "rec_joy_1"])

    # --- Neutral and unusual input ---
    check("'neutral' gives the neutral message", recs.recommend({"neutral": 0.95})["message"] == english_neutral)
    check("'no_clear_emotion' gives the neutral message", recs.recommend({"no_clear_emotion": 0.9})["message"] == english_neutral)
    check("an empty result gives the neutral message", recs.recommend({})["message"] == english_neutral)
    check("None does not crash", recs.recommend(None)["message"] == english_neutral)
    check("an unknown label is ignored", recs.recommend({"banana": 0.99})["recommendations"] == [])
    check("a bad score is ignored", recs.recommend({"sadness": "high"})["recommendations"] == [])
    check("labels are matched ignoring case", ids(recs.recommend({"Sadness": 0.8})) != [])

    # --- Languages ---
    english = recs.recommend({"sadness": 0.8})
    hindi = recs.recommend({"sadness": 0.8}, "hi")
    check("Hindi suggestions differ from English", hindi["recommendations"][0]["text"] != english["recommendations"][0]["text"])
    check("an unsupported language falls back to English", recs.recommend({"sadness": 0.8}, "xx") == english)
    check("no language falls back to English", recs.recommend({"sadness": 0.8}, None) == english)
    check("the neutral message is translated", recs.recommend({}, "te")["message"] != english_neutral)

    texts = recs._TEXTS
    needed = {tip for tips in recs.TIPS.values() for tip in tips} | {"neutral_message"}
    check("English has exactly the needed texts", set(texts["en"]) == needed)
    for code in i18n.SUPPORTED_LANGUAGES:
        check(f"{code}: has every English key", set(texts["en"]) <= set(texts[code]))
        check(f"{code}: has no unknown keys", set(texts[code]) <= set(texts["en"]))
        check(f"{code}: no empty texts", all(str(v).strip() for v in texts[code].values()))

    # --- Coverage and wording ---
    check("every GoEmotions emotion has suggestions", all(label in recs.EMOTION_CATEGORY for label in GO_EMOTIONS))
    check("neutral is not mapped to tips", "neutral" not in recs.EMOTION_CATEGORY)
    check("every category has tips", all(recs.TIPS[c] for c in set(recs.EMOTION_CATEGORY.values())))
    forbidden = ("disorder", "depress", "diagnos")
    check(
        "English tips contain no diagnosis-style words",
        not any(word in text.lower() for key, text in texts["en"].items() if key.startswith("rec_") for word in forbidden),
    )

    if failures:
        print(f"\n{len(failures)} check(s) FAILED.")
        sys.exit(1)
    print("\nAll checks passed.")


if __name__ == "__main__":
    main()