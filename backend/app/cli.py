"""MoodMentor command line.

    moodmentor analyze entries.txt --output results.csv
    moodmentor serve        (starts the API on port 8000)
    moodmentor ui           (starts the web app on port 8501)
"""

import argparse
import csv
import json
import subprocess
import sys
from collections import Counter
from importlib import metadata
from pathlib import Path

MAX_BATCH = 500  # same limit as the API's /api/analyze/batch route
OUTPUT_COLUMNS = [
    "entry", "text", "sentiment", "compound_score",
    "emotion", "emotion_confidence", "safety_alert",
]
URGENT_NOTE = (
    "Some entries may signal an urgent risk (see the safety_alert column). "
    "If someone is in immediate danger, call 112 (India). Free support at any hour: "
    "Tele-MANAS on 14416 or 1-800-891-4416."
)


class InputFileError(Exception):
    """The input file cannot be used. The message is safe to show to the user."""
    
class SetupError(Exception):
    """A first-time setup step is missing or failed. The message is safe to show."""


def read_csv_entries(path):
    """Entries from a CSV: the 'text' column if there is one, otherwise the first column."""
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = [row for row in csv.reader(handle) if row]
    if not rows:
        return []
    header = [cell.strip().lower() for cell in rows[0]]
    if "text" in header:
        column, body = header.index("text"), rows[1:]
    else:
        column, body = 0, rows
    return [
        row[column].strip() for row in body if len(row) > column and row[column].strip()
    ]


def read_entries(path):
    """Read journal entries from a .txt (one per line) or .csv file."""
    path = Path(path)
    if not path.is_file():
        raise InputFileError(f"File not found: {path}")
    suffix = path.suffix.lower()
    try:
        if suffix == ".txt":
            lines = path.read_text(encoding="utf-8-sig").splitlines()
            entries = [line.strip() for line in lines if line.strip()]
        elif suffix == ".csv":
            entries = read_csv_entries(path)
        else:
            raise InputFileError(
                "Only .txt (one entry per line) and .csv files are supported."
            )
    except UnicodeDecodeError:
        raise InputFileError("The file must be saved as UTF-8 text.")
    if not entries:
        raise InputFileError("The file has no entries.")
    return entries


def analyze_entries(entries):
    """Sentiment, emotion and safety flag for each entry (English text only)."""
    from .emotion import attach_emotions
    from .safety import check_urgent
    from .sentiment import NLPResourceError, analyze_batch
    from .translation import detect_language

    for position, text in enumerate(entries, start=1):
        if detect_language(text, "en") != "en":
            raise InputFileError(
                f"Entry {position} is not in English. The command line supports "
                "English text only for now."
            )

    results = []
    try:
        for start in range(0, len(entries), MAX_BATCH):
            results.extend(
                attach_emotions(analyze_batch(entries[start : start + MAX_BATCH]))
            )
    except NLPResourceError:
        raise SetupError(
            "The language resources are not installed yet. "
            "Run this once (needs internet), then try again:  moodmentor setup"
        )
    for item in results:
        item["safety_alert"] = bool(check_urgent(item["original_text"]))
    return results


def to_rows(results):
    """Flat rows for the output file."""
    return [
        {
            "entry": number,
            "text": item["original_text"],
            "sentiment": item["sentiment"],
            "compound_score": item["compound_score"],
            "emotion": item.get("predicted_emotion") or "",
            "emotion_confidence": item.get("emotion_confidence") or "",
            "safety_alert": item["safety_alert"],
        }
        for number, item in enumerate(results, start=1)
    ]


def write_output(rows, path):
    """Save rows as .csv or .json, depending on the file name."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
    elif suffix == ".json":
        path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        raise InputFileError("The output file must end in .csv or .json.")


def print_summary(rows):
    print(f"Analysed {len(rows)} entries.")
    sentiments = Counter(row["sentiment"] for row in rows)
    print("Sentiment:", ", ".join(f"{k} {v}" for k, v in sorted(sentiments.items())))
    emotions = Counter(row["emotion"] or "none" for row in rows)
    print("Emotion:  ", ", ".join(f"{k} {v}" for k, v in emotions.most_common()))


def run_analyze(args):
    entries = read_entries(args.file)
    rows = to_rows(analyze_entries(entries))
    print_summary(rows)
    if args.output:
        write_output(rows, args.output)
        print(f"Saved results to {args.output}")
    if any(row["safety_alert"] for row in rows):
        print(URGENT_NOTE)
    return 0


def run_serve(args):
    import uvicorn

    uvicorn.run("backend.app.main:app", host=args.host, port=args.port)
    return 0


def run_ui(args):
    import frontend  # a namespace package: we only need to know where its folder is

    app_file = Path(list(frontend.__path__)[0]) / "app.py"
    if not app_file.is_file():
        raise InputFileError(f"The web app file was not found: {app_file}")
    command = [sys.executable, "-m", "streamlit", "run", str(app_file),
               "--server.port", str(args.port)]
    return subprocess.call(command)

def run_setup(args):
    """Download the language resources that pip cannot install."""
    steps = [
        ("spaCy English model", [sys.executable, "-m", "spacy", "download", "en_core_web_sm"]),
        ("NLTK data", [sys.executable, "-m", "nltk.downloader", "stopwords", "punkt_tab"]),
    ]
    for label, command in steps:
        print(f"Installing the {label}...")
        if subprocess.call(command) != 0:
            raise SetupError(
                f"Could not install the {label}. Check your internet connection and try again."
            )
    print("Setup finished. You can now run: moodmentor analyze <file>")
    return 0

def get_version():
    try:
        return metadata.version("moodmentor")
    except metadata.PackageNotFoundError:
        return "unknown (not installed)"


def build_parser():
    parser = argparse.ArgumentParser(
        prog="moodmentor",
        description="MoodMentor: emotion detection for journal text. "
        "Not a medical or psychological tool.",
    )
    parser.add_argument("--version", action="version", version=f"moodmentor {get_version()}")
    commands = parser.add_subparsers(dest="command", required=True)

    analyze = commands.add_parser("analyze", help="analyse entries from a .txt or .csv file")
    analyze.add_argument("file", help=".txt (one entry per line) or .csv (a 'text' column)")
    analyze.add_argument("-o", "--output", help="save results as .csv or .json")
    analyze.set_defaults(handler=run_analyze)

    serve = commands.add_parser("serve", help="start the API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.set_defaults(handler=run_serve)

    ui = commands.add_parser("ui", help="start the web app")
    ui.add_argument("--port", type=int, default=8501)
    ui.set_defaults(handler=run_ui)
    setup = commands.add_parser(
        "setup", help="first-time setup: download the language resources (needs internet)"
    )
    setup.set_defaults(handler=run_setup)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.handler(args)
    except (InputFileError, SetupError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())