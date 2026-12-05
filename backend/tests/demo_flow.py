"""Milestone 3 demonstration run.

Walks through the 10-step demo flow from the project brief using the real API code
and the real emotion model, then runs extra checks for safety, privacy and deleting
data. It uses a throwaway in-memory database, so your real moodmentor.db is never
touched. Screen time is real: the script waits a few seconds between heartbeats.

Run from the project root:
    python backend/tests/demo_flow.py
    python backend/tests/demo_flow.py --no-translation    (skips the Telugu translation)

The output is also saved to docs/MILESTONE3_TEST_RESULTS.txt for your slides.
"""

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from backend.app import models  # noqa: E402,F401  (registers the tables)
from backend.app.database import Base, get_db  # noqa: E402
from backend.app.main import app  # noqa: E402

ALICE = "demo.alice@example.com"
BOB = "demo.bob@example.com"
PASSWORD = "DemoPass123"
SUPPORTED = {"en", "hi", "te", "ta", "ml", "kn", "mr"}
ENTRIES = [
    ("happy", "I am very happy today. Everything is going well!"),
    ("sad", "I feel very sad and disappointed today."),
    ("mixed", "I'm excited about the new job but also scared of failing."),
]
TELUGU_TEXT = "ఈ రోజు నాకు చాలా కోపంగా ఉంది, ఎవరూ నా మాట వినడం లేదు."
TELUGU_URGENT = "నాకు ఆత్మహత్య ఆలోచనలు వస్తున్నాయి"


class Report:
    """Prints each line and keeps it for the results file."""

    def __init__(self):
        self.lines = []
        self.passed = 0
        self.failed = 0

    def say(self, text=""):
        print(text)
        self.lines.append(text)

    def step(self, title):
        self.say("")
        self.say("=" * 72)
        self.say(title)
        self.say("=" * 72)

    def check(self, name, condition, detail=""):
        ok = bool(condition)
        if ok:
            self.passed += 1
        else:
            self.failed += 1
        suffix = f"   [{detail}]" if detail != "" else ""
        self.say(("PASS  " if ok else "FAIL  ") + name + suffix)
        return ok

    def show(self, label, value):
        self.say(f"      {label}: {value}")

    def note(self, text):
        self.say("NOTE  " + text)


def body(response):
    try:
        data = response.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def top_scores(result):
    return {item["emotion"]: item["score"] for item in (result.get("top_emotions") or [])}


def run(report, client, with_translation):
    say, check, show, note = report.say, report.check, report.show, report.note

    def api(method, path, token=None, **kwargs):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return client.request(method, path, headers=headers, **kwargs)

    def recommend(token, scores):
        response = api("POST", "/api/recommend", token, json={"scores": scores})
        return response.status_code, body(response)

    def tip_texts(data):
        return [item["text"] for item in data.get("recommendations", [])]

    # ------------------------------------------------------------------ 1
    report.step("DEMO STEP 1: A user registers and logs in")
    r = api("POST", "/api/auth/register",
            json={"full_name": "Demo Alice", "email": ALICE, "password": PASSWORD})
    check("registration returns 201", r.status_code == 201, r.status_code)
    check("the password is never returned", not any("password" in key for key in body(r)))
    r = api("POST", "/api/auth/login", json={"email": ALICE, "password": "WrongPass999"})
    check("a wrong password is refused (401)", r.status_code == 401, r.status_code)
    r = api("POST", "/api/auth/login", json={"email": ALICE, "password": PASSWORD})
    alice = body(r).get("access_token")
    check("login returns a token", r.status_code == 200 and bool(alice), r.status_code)
    check("a page that needs a login refuses a visitor (401)",
          api("GET", "/api/dashboard").status_code == 401)
    if not alice:
        say("Cannot continue without a login.")
        return
    show("signed in as", body(r).get("user", {}).get("full_name"))

    # ------------------------------------------------------------------ 2
    report.step("DEMO STEP 2: The user selects a language (English, Telugu or Hindi)")
    r = api("GET", "/api/languages")
    codes = [item["code"] for item in body(r).get("languages", [])]
    check("English, Hindi, Telugu, Tamil, Malayalam, Kannada and Marathi are offered",
          SUPPORTED <= set(codes), codes)
    r = api("GET", "/api/settings/language", alice)
    check("a new user starts in English", body(r).get("language") == "en", body(r))
    status, data = recommend(alice, {"sadness": 0.9})
    check("the suggestions endpoint exists", status == 200, status)
    english_texts = tip_texts(data)
    r = api("PATCH", "/api/settings/language", alice, json={"language": "te"})
    check("choosing Telugu is accepted", r.status_code == 200 and body(r).get("language") == "te",
          r.status_code)
    status, data = recommend(alice, {"sadness": 0.9})
    telugu_texts = tip_texts(data)
    check("suggestions now come in Telugu",
          data.get("language") == "te" and bool(telugu_texts) and telugu_texts != english_texts)
    if english_texts and telugu_texts:
        show("English tip", english_texts[0])
        show("Telugu tip", telugu_texts[0])

    # ------------------------------------------------------------------ 3
    report.step("DEMO STEP 3: The user enters journal entries")
    say("(the first analysis loads the emotion model, so it can take a few seconds)")
    results = {}
    for name, text in ENTRIES:
        r = api("POST", "/api/analyze", alice, json={"text": text})
        results[name] = body(r)
        check(f"the {name} entry is analyzed and saved", r.status_code == 200, r.status_code)
        show(f"{name} entry", text)
    if any(not data for data in results.values()):
        say("Cannot continue: an entry could not be analyzed.")
        return

    # ------------------------------------------------------------------ 4
    report.step("DEMO STEP 4: The AI detects the user's emotions")
    for name, _ in ENTRIES:
        data = results[name]
        show(name, f"sentiment {data.get('sentiment')} (compound {data.get('compound_score')}), "
                   f"emotion {data.get('emotion_emoji')} {data.get('emotion_name')}, "
                   f"confidence {data.get('emotion_confidence')}")
        show("   top 3", ", ".join(f"{label} {score:.2f}" for label, score in top_scores(data).items()))
    check("the happy entry is read as joy", results["happy"].get("predicted_emotion") == "joy",
          results["happy"].get("predicted_emotion"))
    check("the sad entry is read as sadness", results["sad"].get("predicted_emotion") == "sadness",
          results["sad"].get("predicted_emotion"))
    check("every entry has a sentiment label and an emotion",
          all(d.get("sentiment") and d.get("predicted_emotion") for d in results.values()))
    engines = sorted({str(d.get("emotion_engine")) for d in results.values()})
    note(f"emotion engine that produced these results: {', '.join(engines)}")
    if engines != ["finetuned"]:
        note("this is NOT the fine-tuned MoodMentor BERT. Your slides must name the model that "
             "really ran (check EMOTION_ENGINE in backend/.env and access to the model repo).")

    # ------------------------------------------------------------------ 5
    report.step("DEMO STEP 5: The recommendation engine shows suggestions")
    sad = results["sad"]
    status, data = recommend(alice, top_scores(sad))
    recs = data.get("recommendations", [])
    check("a clearly sad entry gets suggestions", status == 200 and len(recs) >= 1, status)
    check("the first suggestion belongs to the sadness group", bool(recs) and recs[0]["category"] == "sadness")
    check("every suggestion reaches the 0.50 threshold", all(item["confidence"] >= 0.5 for item in recs))
    check("no suggestion appears twice", len({item["id"] for item in recs}) == len(recs))
    check("at most four suggestions are shown", len(recs) <= 4)
    show("suggestions language", data.get("language"))
    for item in recs:
        show(f"{item['category']} ({item['confidence']})", item["text"])
    status, data = recommend(alice, {"neutral": 0.95})
    check("a neutral entry gets the neutral message, not tips",
          status == 200 and data.get("recommendations") == [] and bool(data.get("message")))
    status, data = recommend(alice, {"sadness": 0.49})
    check("a score of 0.49 gives no suggestions", status == 200 and data.get("recommendations") == [])
    status, data = recommend(alice, {"sadness": 0.50})
    check("a score of exactly 0.50 gives suggestions", status == 200 and bool(data.get("recommendations")))
    status, data = recommend(alice, {"wonder": 0.9})
    check("an emotion with no suggestions is ignored safely", status == 200 and data.get("recommendations") == [])
    r = api("POST", "/api/recommend", alice, json={"scores": {"sadness": 1.5}})
    check("an impossible score is rejected (422)", r.status_code == 422, r.status_code)

    # ------------------------------------------------------------------ 6
    report.step("DEMO STEP 6: The user accepts or rejects a suggestion")
    analysis_id = sad.get("analysis_id")
    check("the saved entry has an id", isinstance(analysis_id, int), analysis_id)
    if recs and isinstance(analysis_id, int):
        first = recs[0]["id"]
        r = api("POST", "/api/recommend/feedback", alice,
                json={"analysis_id": analysis_id, "tip_id": first, "decision": "accepted"})
        check("accepting a suggestion is saved", r.status_code == 200, r.status_code)
        expected = {first: "accepted"}
        if len(recs) > 1:
            second = recs[1]["id"]
            r = api("POST", "/api/recommend/feedback", alice,
                    json={"analysis_id": analysis_id, "tip_id": second, "decision": "rejected"})
            check("rejecting a suggestion is saved", r.status_code == 200, r.status_code)
            expected[second] = "rejected"
        r = api("GET", f"/api/recommend/feedback/{analysis_id}", alice)
        check("the choices are remembered for that entry", body(r).get("choices") == expected, body(r))
        api("POST", "/api/recommend/feedback", alice,
            json={"analysis_id": analysis_id, "tip_id": first, "decision": "rejected"})
        api("POST", "/api/recommend/feedback", alice,
            json={"analysis_id": analysis_id, "tip_id": first, "decision": "accepted"})
        r = api("GET", "/api/recommend/stats", alice)
        stats = body(r)
        check("changing your mind does not count twice",
              stats.get("accepted") == 1 and stats.get("rejected") == (1 if len(recs) > 1 else 0), stats)
        r = api("POST", "/api/recommend/feedback", alice,
                json={"analysis_id": analysis_id, "tip_id": "rec_made_up", "decision": "accepted"})
        check("an unknown suggestion is refused (400)", r.status_code == 400, r.status_code)
        show("accepted / rejected", f"{stats.get('accepted')} / {stats.get('rejected')}")

    # ------------------------------------------------------------------ 7
    report.step("DEMO STEP 7: Daily screen time is recorded (real time, about 6 seconds)")
    r = api("GET", "/api/screen-time/settings", alice)
    check("tracking is off until the user opts in", body(r).get("enabled") is False, body(r))
    r = api("POST", "/api/screen-time/heartbeat", alice, json={"activity": "journal"})
    check("without consent nothing is tracked", body(r) == {"tracking": False}, body(r))
    r = api("PATCH", "/api/screen-time/settings", alice, json={"enabled": True})
    check("the user opts in", body(r).get("enabled") is True, body(r))
    api("POST", "/api/screen-time/heartbeat", alice, json={"activity": "journal"})
    say("      ... using the journal for 3 seconds")
    time.sleep(3)
    api("POST", "/api/screen-time/heartbeat", alice, json={"activity": "journal"})
    say("      ... viewing recommendations for 2 seconds")
    time.sleep(2)
    r = api("POST", "/api/screen-time/heartbeat", alice, json={"activity": "recommendations"})
    check("a heartbeat while opted in is counted", body(r).get("tracking") is True, body(r))
    r = api("POST", "/api/screen-time/heartbeat", alice, json={"activity": "hacking"})
    check("an unknown activity is rejected (422)", r.status_code == 422, r.status_code)

    # ------------------------------------------------------------------ 8
    report.step("DEMO STEP 8: The dashboard shows daily usage, emotions and history")
    r = api("GET", "/api/screen-time/today", alice)
    today = body(r)
    total = today.get("total_seconds", 0)
    check("today's total is about 5 seconds", 4 <= total <= 9, total)
    check("journal time and recommendation time are both recorded",
          today.get("activities", {}).get("journal", 0) >= 2
          and today.get("activities", {}).get("recommendations", 0) >= 1, today.get("activities"))
    show("today", f"{today.get('date')}: {today.get('hours')} h {today.get('minutes')} min ({total} s)")
    show("by activity (seconds)", today.get("activities"))
    r = api("GET", "/api/dashboard", alice)
    dash = body(r)
    summary = dash.get("summary", {})
    check("the dashboard counts the 3 saved entries", summary.get("total_entries") == 3, summary.get("total_entries"))
    check("the sentiment counts add up to 3", sum(i["count"] for i in dash.get("sentiment_counts", [])) == 3)
    check("emotions are counted", len(dash.get("emotion_counts", [])) >= 1)
    check("the emotional rhythm has one point per entry", len(dash.get("rhythm", [])) == 3)
    show("most common emotion", [e["name"] for e in summary.get("most_common_emotions", [])])
    show("emotion counts", {e["name"]: e["count"] for e in dash.get("emotion_counts", [])})
    r = api("GET", "/api/history", alice)
    check("the history lists the 3 entries, newest first",
          body(r).get("total") == 3 and body(r).get("items", [{}])[0].get("original_text") == ENTRIES[-1][1])
    r = api("GET", "/api/recommend/stats", alice)
    show("suggestion choices", {k: v for k, v in body(r).items() if k != "categories"})

    # ------------------------------------------------------------------ 9
    report.step("DEMO STEP 9: The user opens the monthly analytics")
    r = api("GET", "/api/screen-time/month", alice)
    month = body(r)
    check("the monthly endpoint answers", r.status_code == 200, r.status_code)
    check("the month's total equals today's total (it is the only day)",
          month.get("total_seconds") == total, month.get("total_seconds"))
    check("one day has recorded usage", month.get("days_with_data") == 1, month.get("days_with_data"))
    check("the average is over days with usage", month.get("average_seconds_per_active_day") == total)
    check("every day up to today is listed", bool(month.get("days")) and month["days"][-1]["date"] == today.get("date"))
    check("today is the most active day",
          (month.get("most_active_day") or {}).get("date") == today.get("date"))
    check("with one day of data there is no 'least active day'", month.get("least_active_day") is None)
    check("the weekly totals add up to the month's total",
          sum(w["seconds"] for w in month.get("weeks", [])) == total)
    check("a short history gets a 'limited data' insight",
          any(i.get("code") == "limited_data" for i in month.get("insights", [])), month.get("insights"))
    check("the current month can be opened from the month list",
          any(m["year"] == month.get("year") and m["month"] == month.get("month")
              for m in month.get("available_months", [])))
    year, mon = int(today["date"][:4]), int(today["date"][5:7])
    prev_year, prev_mon = (year - 1, 12) if mon == 1 else (year, mon - 1)
    r = api("GET", "/api/screen-time/month", alice, params={"year": prev_year, "month": prev_mon})
    check("a previous month with no usage shows honest zeros",
          r.status_code == 200 and body(r).get("total_seconds") == 0
          and any(i.get("code") == "no_data" for i in body(r).get("insights", [])), r.status_code)
    r = api("GET", "/api/screen-time/month", alice, params={"year": year, "month": 13})
    check("an impossible month is rejected (422)", r.status_code == 422, r.status_code)
    show("this month", f"{month.get('total_hours')} h {month.get('total_minutes')} min "
                       f"({month.get('total_seconds')} s), average per active day "
                       f"{month.get('average_seconds_per_active_day')} s")
    show("insights", [i.get("code") for i in month.get("insights", [])])

    # ------------------------------------------------------------------ 10
    report.step("DEMO STEP 10: The user changes the language and the app follows")
    r = api("POST", "/api/auth/login", json={"email": ALICE, "password": PASSWORD})
    alice2 = body(r).get("access_token")
    check("logging in again works", r.status_code == 200 and bool(alice2), r.status_code)
    r = api("GET", "/api/settings/language", alice2)
    check("the language chosen earlier (Telugu) survives logging out and in",
          body(r).get("language") == "te", body(r))
    r = api("PATCH", "/api/settings/language", alice2, json={"language": "hi"})
    check("changing to Hindi is accepted", r.status_code == 200 and body(r).get("language") == "hi")
    status, data = recommend(alice2, {"sadness": 0.9})
    hindi_texts = tip_texts(data)
    check("suggestions are now in Hindi",
          data.get("language") == "hi" and bool(hindi_texts)
          and hindi_texts != telugu_texts and hindi_texts != english_texts)
    if hindi_texts:
        show("Hindi tip", hindi_texts[0])
    r = api("PATCH", "/api/settings/language", alice2, json={"language": "xx"})
    check("an unsupported language is refused (400)", r.status_code == 400, r.status_code)
    r = api("GET", "/api/settings/language", alice2)
    check("a refused change keeps the old language", body(r).get("language") == "hi", body(r))
    api("PATCH", "/api/settings/language", alice2, json={"language": "en"})

    # ------------------------------------------------------------------ extras
    report.step("EXTRA CHECK A: The safety message")
    r = api("POST", "/api/analyze", alice2, params={"save": "false"}, json={"text": "I want to die"})
    check("worrying English wording raises the safety alert", body(r).get("safety_alert") is True,
          r.status_code)
    r = api("POST", "/api/analyze", alice2, params={"save": "false"},
            json={"text": "I had a lovely day with my friends."})
    check("ordinary wording does not", body(r).get("safety_alert") is False, r.status_code)

    if with_translation:
        report.step("EXTRA CHECK B: Typing in your own language (Telugu)")
        say("(the first translation loads the translation model, so it can take a while)")
        r = api("POST", "/api/analyze", alice2, params={"save": "false"}, json={"text": TELUGU_TEXT})
        data = body(r)
        check("Telugu text is analyzed", r.status_code == 200, r.status_code)
        check("the language is recognized as Telugu", data.get("source_language") == "te",
              data.get("source_language"))
        check("an English translation is returned", bool(data.get("translated_text")))
        check("the user's own words are what comes back", data.get("original_text") == TELUGU_TEXT)
        show("English translation", data.get("translated_text"))
        show("emotion", f"{data.get('emotion_emoji')} {data.get('emotion_name')} "
                        f"(confidence {data.get('emotion_confidence')})")
        note("translation can change the meaning. Check that the English above matches the Telugu.")
        r = api("POST", "/api/analyze", alice2, params={"save": "false"}, json={"text": TELUGU_URGENT})
        check("the Telugu word for suicide raises the safety alert", body(r).get("safety_alert") is True,
              r.status_code)

    report.step("EXTRA CHECK C: Users cannot see each other's data")
    r = api("POST", "/api/auth/register",
            json={"full_name": "Demo Bob", "email": BOB, "password": PASSWORD})
    check("a second user registers", r.status_code == 201, r.status_code)
    bob = body(api("POST", "/api/auth/login", json={"email": BOB, "password": PASSWORD})).get("access_token")
    check("the second user logs in", bool(bob))
    if bob:
        check("Bob's history is empty", body(api("GET", "/api/history", bob)).get("total") == 0)
        check("Bob's dashboard is empty",
              body(api("GET", "/api/dashboard", bob)).get("summary", {}).get("total_entries") == 0)
        check("Bob has no screen time",
              body(api("GET", "/api/screen-time/today", bob)).get("total_seconds") == 0)
        check("Bob has no suggestion choices",
              body(api("GET", "/api/recommend/stats", bob)).get("total") == 0)
        if isinstance(analysis_id, int):
            r = api("POST", "/api/recommend/feedback", bob,
                    json={"analysis_id": analysis_id, "tip_id": "rec_sadness_1", "decision": "accepted"})
            check("Bob cannot respond to Alice's entry (404)", r.status_code == 404, r.status_code)
            r = api("GET", f"/api/recommend/feedback/{analysis_id}", bob)
            check("Bob cannot read Alice's choices", body(r).get("choices") == {}, body(r))
        check("Alice's history is unchanged",
              body(api("GET", "/api/history", alice2)).get("total") == 3)

    report.step("EXTRA CHECK D: Opting out and deleting data")
    r = api("PATCH", "/api/screen-time/settings", alice2, json={"enabled": False})
    check("the user opts out", body(r).get("enabled") is False, body(r))
    r = api("POST", "/api/screen-time/heartbeat", alice2, json={"activity": "journal"})
    check("after opting out nothing is tracked", body(r) == {"tracking": False}, body(r))
    r = api("GET", "/api/screen-time/today", alice2)
    check("earlier records are kept until the user deletes them", body(r).get("total_seconds") == total,
          body(r).get("total_seconds"))
    r = api("DELETE", "/api/screen-time", alice2)
    check("deleting screen time works", r.status_code == 200, r.status_code)
    check("screen time is then zero",
          body(api("GET", "/api/screen-time/today", alice2)).get("total_seconds") == 0)
    r = api("DELETE", "/api/history", alice2)
    check("deleting all entries removes the 3 saved entries", body(r).get("deleted") == 3, body(r))
    check("deleting entries also removes the choices made on them",
          body(api("GET", "/api/recommend/stats", alice2)).get("total") == 0)
    check("the dashboard is empty afterwards",
          body(api("GET", "/api/dashboard", alice2)).get("summary", {}).get("total_entries") == 0)


def main():
    parser = argparse.ArgumentParser(description="Milestone 3 demonstration run")
    parser.add_argument("--no-translation", action="store_true", help="skip the Telugu translation step")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Telugu and emoji print safely

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    report = Report()
    report.say(f"MoodMentor Milestone 3 demonstration run, {datetime.now():%Y-%m-%d %H:%M}")
    report.say("Database: throwaway in-memory database (moodmentor.db is not used)")
    try:
        run(report, TestClient(app, raise_server_exceptions=False), not args.no_translation)
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
        report.say("")
        report.say("=" * 72)
        report.say(f"RESULT: {report.passed} passed, {report.failed} failed")
        out = ROOT / "docs" / "MILESTONE3_TEST_RESULTS.txt"
        out.parent.mkdir(exist_ok=True)
        out.write_text("\n".join(report.lines) + "\n", encoding="utf-8")
        print(f"Saved to {out}")
    sys.exit(1 if report.failed else 0)


if __name__ == "__main__":
    main()