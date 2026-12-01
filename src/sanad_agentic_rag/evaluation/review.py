"""Local review page for the retrieval test set.

`eval/questions.jsonl` holds the questions and drafted record IDs, `eval/judgments.jsonl` the
reviewer's verdicts. Neither holds source text: that is read from the local database and only
sent to the browser. Every click is saved at once.
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from sanad_agentic_rag.store import Store

PAGE = Path(__file__).with_name("review.html")

# A question about the question itself (should it be answered?) has no record.
NO_RECORD = ""
VERDICTS = {"relevant", "not", "skip"}
UNANSWERABLE_VERDICTS = {"unanswerable", "answerable", "skip"}
STATUSES = {"pending", "kept", "dropped"}


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    """Replace the file in one step, so an interrupted save cannot truncate it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    temporary.write_text(text, encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def _load_records(store: Store, ids: set[str]) -> dict[str, dict]:
    """The content shown for each record ID, `quran:sura:aya` or `hadith:id`."""
    passages: dict[str, list[tuple[int, int]]] = {}
    for tafsir in store.iter_tafsir():
        passages.setdefault(tafsir.text, []).append((tafsir.sura, tafsir.aya))

    records = {}
    for record_id in ids:
        kind, _, key = record_id.partition(":")
        if kind == "quran":
            sura, aya = map(int, key.split(":"))
            ayah, tafsir = store.get_ayah(sura, aya), store.get_tafsir(sura, aya)
            if not ayah or not tafsir:
                raise ValueError(f"no such record: {record_id}")
            records[record_id] = {
                "kind": kind,
                "ref": key,
                "ayat": [
                    {"ref": f"{s}:{a}", "uthmani": store.get_ayah(s, a).uthmani}
                    for s, a in passages[tafsir.text]
                ],
                "tafsir": tafsir.text,
            }
        else:
            hadith = store.get_hadith(int(key)) if kind == "hadith" else None
            if not hadith:
                raise ValueError(f"no such record: {record_id}")
            records[record_id] = {
                "kind": kind,
                "ref": key,
                "text": hadith.text,
                "explanation": hadith.explanation,
                "grade": hadith.grade,
                "attribution": hadith.attribution,
            }
    return records


class Review:
    """The test set and its verdicts. Safe to call from several request threads."""

    def __init__(self, store: Store, questions_path: Path, judgments_path: Path) -> None:
        self.questions_path = questions_path
        self.judgments_path = judgments_path
        self.questions = _read_jsonl(questions_path)
        if not self.questions:
            raise ValueError(f"no questions in {questions_path}")
        self.judgments = {
            (j["question_id"], j["doc"]): j["verdict"] for j in _read_jsonl(judgments_path)
        }
        self.records = _load_records(store, {d for q in self.questions for d in q["relevant"]})
        self._lock = threading.Lock()

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "questions": self.questions,
                "records": self.records,
                "judgments": self._judgment_rows(),
            }

    def judge(self, question_id: str, doc: str, verdict: str) -> dict:
        with self._lock:
            question = self._question(question_id)
            docs = question["relevant"] or [NO_RECORD]
            allowed = VERDICTS if question["relevant"] else UNANSWERABLE_VERDICTS
            if doc not in docs or verdict not in allowed:
                raise ValueError(f"cannot record {verdict!r} for {question_id} {doc!r}")
            self.judgments[question_id, doc] = verdict
            _write_jsonl(self.judgments_path, self._judgment_rows())
            reviewed = all((question_id, d) in self.judgments for d in docs)
            if reviewed and question["status"] == "pending":
                question["status"] = "kept"
                _write_jsonl(self.questions_path, self.questions)
            return question

    def update_question(
        self, question_id: str, text: str | None = None, status: str | None = None
    ) -> dict:
        with self._lock:
            question = self._question(question_id)
            if status is not None:
                if status not in STATUSES:
                    raise ValueError(f"unknown status {status!r}")
                question["status"] = status
            if text is not None:
                if not text.strip():
                    raise ValueError("a question cannot be empty")
                question["question"] = text.strip()
            _write_jsonl(self.questions_path, self.questions)
            return question

    def _question(self, question_id: str) -> dict:
        for question in self.questions:
            if question["id"] == question_id:
                return question
        raise ValueError(f"unknown question {question_id!r}")

    def _judgment_rows(self) -> list[dict]:
        return [
            {"question_id": q, "doc": d, "verdict": v}
            for (q, d), v in sorted(self.judgments.items())
        ]


def make_server(review: Review, port: int) -> ThreadingHTTPServer:
    """A server for this machine only."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if not self._local():
                return
            if self.path == "/":
                self._send(200, "text/html; charset=utf-8", PAGE.read_bytes())
            elif self.path == "/api/data":
                self._json(200, review.snapshot())
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self) -> None:
            # Requiring JSON stops other web pages from posting here with a plain form.
            if not self._local():
                return
            if self.headers.get("Content-Type") != "application/json":
                self._json(415, {"error": "expected application/json"})
                return
            try:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/api/judge":
                    question = review.judge(body["question_id"], body["doc"], body["verdict"])
                elif self.path == "/api/question":
                    question = review.update_question(
                        body["id"], body.get("question"), body.get("status")
                    )
                else:
                    self._json(404, {"error": "not found"})
                    return
            except (KeyError, TypeError, ValueError) as error:
                self._json(400, {"error": str(error)})
                return
            self._json(200, question)

        def _local(self) -> bool:
            """Refuse other host names, so a web site cannot reach this through DNS tricks."""
            port = self.server.server_address[1]
            if self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return True
            self._json(403, {"error": "forbidden host"})
            return False

        def _json(self, status: int, value: object) -> None:
            body = json.dumps(value, ensure_ascii=False).encode()
            self._send(status, "application/json; charset=utf-8", body)

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
