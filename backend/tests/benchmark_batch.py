"""Time the batch analysis of 500 journal entries (Milestone 4 target: under 2 minutes).

Run from the project folder with the virtual environment active:
    python -m backend.tests.benchmark_batch

It uses a throwaway in-memory database and the real emotion model, calls the real
/api/analyze/batch route, and saves a log to docs/MILESTONE4_BENCHMARK.txt.
The entries are 25 different English sentences repeated 20 times (synthetic data).
"""

import os
import platform
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app import models  # noqa: F401  (registers the tables)
from backend.app.database import Base, get_db
from backend.app.main import app

ENTRY_COUNT = 500
RUNS = 3
TARGET_SECONDS = 120
LOG_FILE = Path("docs") / "MILESTONE4_BENCHMARK.txt"

SENTENCES = [
    "I am very happy today. Everything is going well!",
    "I feel very sad and disappointed today.",
    "I'm excited about the new job but also scared of failing.",
    "The meeting starts at 10 AM tomorrow.",
    "I am so angry that nobody listens to me.",
    "I feel calm after a long walk in the evening.",
    "I am worried about my exam results next week.",
    "My friend surprised me with a lovely gift.",
    "I feel lonely when I come back to my room.",
    "I am proud of finishing my project on time.",
    "I could not sleep because of all the stress.",
    "The lecture was boring and I lost focus.",
    "I am grateful for my family's support.",
    "I am nervous about the presentation tomorrow.",
    "Today was an ordinary day at college.",
    "I feel embarrassed about what I said in class.",
    "I am looking forward to the weekend trip.",
    "I am tired and a little overwhelmed with work.",
    "That news made me really hopeful.",
    "I was disgusted by the messy canteen.",
    "I miss my old school friends a lot.",
    "I laughed so much with my roommates tonight.",
    "I feel confused about what to do after graduation.",
    "I am relieved that the interview is over.",
    "I felt hurt when my plans were cancelled.",
]

log_lines = []


def say(message=""):
    print(message)
    log_lines.append(message)


engine = create_engine(
    "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(engine)


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


def main():
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)

    body = {"full_name": "Benchmark", "email": "bench@example.com", "password": "GoodPass123"}
    client.post("/api/auth/register", json=body)
    login = client.post(
        "/api/auth/login", json={"email": body["email"], "password": body["password"]}
    )
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}

    entries = [SENTENCES[i % len(SENTENCES)] for i in range(ENTRY_COUNT)]

    say("MoodMentor Milestone 4 benchmark: batch analysis of 500 entries")
    say(f"Run on {datetime.now():%Y-%m-%d %H:%M}")
    say(f"Machine: {platform.processor() or platform.machine()}, {os.cpu_count()} logical CPUs, "
        f"Python {platform.python_version()}, {platform.system()} {platform.release()}")
    try:
        import torch

        say(f"PyTorch {torch.__version__}, GPU available: {torch.cuda.is_available()}")
    except Exception:
        say("PyTorch: not importable here")
    say(f"Data: {ENTRY_COUNT} synthetic English entries ({len(SENTENCES)} different sentences repeated)")
    say("Database: throwaway in-memory database, results are saved (save=true)")
    say()

    # Warm-up: the first request loads the emotion model, so it is timed separately.
    start = time.perf_counter()
    warm = client.post("/api/analyze?save=false", json={"text": SENTENCES[0]}, headers=headers)
    cold_seconds = time.perf_counter() - start
    if warm.status_code != 200:
        say(f"Warm-up request failed with status {warm.status_code}: {warm.text[:200]}")
        sys.exit(1)
    say(f"First request (includes loading the emotion model): {cold_seconds:.1f} s")

    timings = []
    for run in range(1, RUNS + 1):
        start = time.perf_counter()
        response = client.post("/api/analyze/batch", json={"texts": entries}, headers=headers)
        seconds = time.perf_counter() - start
        if response.status_code != 200:
            say(f"Run {run} FAILED with status {response.status_code}: {response.text[:200]}")
            sys.exit(1)
        data = response.json()
        with_emotion = sum(1 for item in data["results"] if item.get("predicted_emotion"))
        engine_used = data["results"][0].get("emotion_engine")
        timings.append(seconds)
        say(f"Run {run}: {data['count']} entries in {seconds:.1f} s "
            f"({data['count'] / seconds:.1f} entries/s), "
            f"{with_emotion} with an emotion, engine: {engine_used}")

    median = statistics.median(timings)
    say()
    say(f"Median of {RUNS} runs: {median:.1f} s for {ENTRY_COUNT} entries")
    say(f"Target: under {TARGET_SECONDS} s")
    say("RESULT: target MET" if median < TARGET_SECONDS else "RESULT: target NOT MET")
    say("Note: measured on this machine only, with short synthetic entries. "
        "Longer real entries or other hardware can be slower.")

    LOG_FILE.parent.mkdir(exist_ok=True)
    LOG_FILE.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    say(f"Saved to {LOG_FILE.resolve()}")


if __name__ == "__main__":
    with patch.dict(os.environ, {"SECRET_KEY": "t" * 64}):
        main()