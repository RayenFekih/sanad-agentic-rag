import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from conftest import TEXTS

from sanad_agentic_rag.cli import main
from sanad_agentic_rag.evaluation.review import Review, make_server
from sanad_agentic_rag.store import Store


@pytest.fixture
def files(tmp_path: Path, uthmani_file, muyassar_file, hadith_file):
    db = tmp_path / "store.db"
    common = ["--db", str(db), "--version", "1", "--retrieved", "unknown"]
    # The first two ayat share one tafsir passage.
    shared = [TEXTS[0], TEXTS[0], TEXTS[2]]
    for dataset, file in [
        ("quran-uthmani", uthmani_file()),
        ("tafsir-muyassar", muyassar_file(texts=shared)),
        ("hadith", hadith_file()),
    ]:
        assert main(["ingest", dataset, "--file", str(file), *common]) == 0
    questions = tmp_path / "questions.jsonl"
    rows = [
        {"id": "q1", "level": "direct", "question": "أين ذهب الولد؟", "status": "pending"}
        | {"relevant": ["quran:1:1", "hadith:1"]},
        {"id": "q2", "level": "unanswerable", "question": "ما السعر؟", "status": "pending"}
        | {"relevant": []},
    ]
    questions.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return db, questions, tmp_path / "judgments.jsonl"


def load(files) -> Review:
    db, questions, judgments = files
    with Store(db) as store:
        return Review(store, questions, judgments)


def test_records_are_shown_with_their_shared_passage(files):
    records = load(files).records
    assert [a["ref"] for a in records["quran:1:1"]["ayat"]] == ["1:1", "2:1"]
    assert records["hadith:1"]["grade"] == "درجة تجريبية"


def test_verdicts_are_saved_and_reloaded(files):
    review = load(files)
    assert review.judge("q1", "quran:1:1", "relevant")["status"] == "pending"
    assert review.judge("q1", "hadith:1", "not")["status"] == "kept"
    review.judge("q2", "", "unanswerable")
    review.update_question("q2", text="ما السعر اليوم؟", status="dropped")

    again = load(files)
    assert again.judgments["q1", "hadith:1"] == "not"
    assert again.questions[1]["question"] == "ما السعر اليوم؟"
    assert again.questions[1]["status"] == "dropped"
    # Only questions and record IDs are written, never source text.
    saved = files[1].read_text(encoding="utf-8") + files[2].read_text(encoding="utf-8")
    assert TEXTS[0] not in saved


@pytest.mark.parametrize(
    ("question", "doc", "verdict"),
    [("q1", "hadith:9", "relevant"), ("q1", "quran:1:1", "answerable"), ("q9", "", "skip")],
)
def test_invalid_verdicts_are_refused(files, question, doc, verdict):
    with pytest.raises(ValueError):
        load(files).judge(question, doc, verdict)


def test_server_serves_the_page_and_refuses_outsiders(files):
    server = make_server(load(files), 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def call(path, body=None, **headers):
        data = json.dumps(body).encode() if body else None
        request = urllib.request.Request(base + path, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    try:
        assert b"Test set review" in call("/")[1]
        assert len(json.loads(call("/api/data")[1])["questions"]) == 2
        verdict = {"question_id": "q2", "doc": "", "verdict": "answerable"}
        json_type = {"Content-Type": "application/json"}
        assert call("/api/judge", verdict, **json_type)[0] == 200
        assert call("/api/judge", verdict | {"verdict": "x"}, **json_type)[0] == 400
        assert call("/api/judge", verdict, **{"Content-Type": "text/plain"})[0] == 415
        assert call("/api/data", Host="evil.example")[0] == 403
    finally:
        server.shutdown()
        server.server_close()
