"""Pytest tests for the moodmentor command line.

    python -m pytest backend/tests/test_cli.py -v
"""

import csv

import pytest

from backend.app import cli


def write(tmp_path, name, content):
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return path


# --- reading input files ----------------------------------------------------


def test_txt_gives_one_entry_per_line(tmp_path):
    path = write(tmp_path, "entries.txt", "I am happy\n\n  I am sad  \n")
    assert cli.read_entries(path) == ["I am happy", "I am sad"]


def test_csv_uses_the_text_column(tmp_path):
    path = write(tmp_path, "entries.csv", "id,text\n1,I am happy\n2,I am sad\n")
    assert cli.read_entries(path) == ["I am happy", "I am sad"]


def test_csv_without_a_text_column_uses_the_first_column(tmp_path):
    path = write(tmp_path, "entries.csv", "I am happy,a\nI am sad,b\n")
    assert cli.read_entries(path) == ["I am happy", "I am sad"]


# --- error handling (negative cases) ---------------------------------------


def test_missing_file_is_refused(tmp_path):
    with pytest.raises(cli.InputFileError):
        cli.read_entries(tmp_path / "nope.txt")


@pytest.mark.parametrize("name, content", [("empty.txt", "\n\n"), ("header_only.csv", "text\n")])
def test_file_without_entries_is_refused(tmp_path, name, content):
    with pytest.raises(cli.InputFileError):
        cli.read_entries(write(tmp_path, name, content))


def test_unsupported_file_type_is_refused(tmp_path):
    with pytest.raises(cli.InputFileError):
        cli.read_entries(write(tmp_path, "entries.pdf", "I am happy"))


def test_bad_file_gives_a_message_and_exit_code_1(tmp_path, capsys):
    code = cli.main(["analyze", str(tmp_path / "nope.txt")])

    assert code == 1
    assert "File not found" in capsys.readouterr().err


def test_unknown_output_type_is_refused(tmp_path):
    with pytest.raises(cli.InputFileError):
        cli.write_output([], tmp_path / "results.xlsx")


# --- the real thing: file in, results file out (uses the real emotion model) -


def test_analyze_writes_a_csv_with_emotions(tmp_path, monkeypatch):
    monkeypatch.delenv("EMOTION_ENABLED", raising=False)
    source = write(
        tmp_path,
        "entries.txt",
        "I am very happy today. Everything is going well!\n"
        "I feel very sad and disappointed today.\n",
    )
    output = tmp_path / "results.csv"

    code = cli.main(["analyze", str(source), "--output", str(output)])

    with output.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    assert code == 0
    assert [row["emotion"] for row in rows] == ["joy", "sadness"]
    assert [row["sentiment"] for row in rows] == ["Positive", "Negative"]
    assert list(rows[0]) == cli.OUTPUT_COLUMNS
    
# --- first-time setup -------------------------------------------------------


def test_missing_language_resources_give_a_setup_hint(tmp_path, monkeypatch, capsys):
    from backend.app import sentiment

    def missing(texts):
        raise sentiment.NLPResourceError("spaCy model 'en_core_web_sm' is missing.")

    monkeypatch.setattr(sentiment, "analyze_batch", missing)
    source = write(tmp_path, "entries.txt", "I am happy\n")

    code = cli.main(["analyze", str(source)])

    assert code == 1
    assert "moodmentor setup" in capsys.readouterr().err


def test_setup_downloads_the_language_resources(monkeypatch):
    calls = []
    monkeypatch.setattr(cli.subprocess, "call", lambda command: calls.append(command) or 0)

    code = cli.main(["setup"])

    joined = [" ".join(command) for command in calls]
    assert code == 0
    assert any("spacy download en_core_web_sm" in text for text in joined)
    assert any("nltk.downloader stopwords punkt_tab" in text for text in joined)


def test_setup_failure_gives_a_message(monkeypatch, capsys):
    monkeypatch.setattr(cli.subprocess, "call", lambda command: 1)

    code = cli.main(["setup"])

    assert code == 1
    assert "internet" in capsys.readouterr().err