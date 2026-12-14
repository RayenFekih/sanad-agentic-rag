"""SQLite storage: one table per source file, each replaced all at once."""

import json
import sqlite3
import threading
from collections.abc import Iterator, Sequence
from pathlib import Path

from sanad_agentic_rag.models import (
    Ayah,
    Category,
    Dataset,
    Hadith,
    HadithData,
    SimpleAyah,
    SourceStamp,
    Tafsir,
    UthmaniAyah,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS stamps (
    dataset TEXT PRIMARY KEY, version TEXT NOT NULL, retrieved TEXT NOT NULL,
    sha256 TEXT NOT NULL, notice TEXT);
CREATE TABLE IF NOT EXISTS quran_uthmani (
    sura INTEGER, aya INTEGER, text TEXT NOT NULL, PRIMARY KEY (sura, aya));
CREATE TABLE IF NOT EXISTS quran_simple (
    sura INTEGER, aya INTEGER, text TEXT NOT NULL, matching_text TEXT NOT NULL,
    PRIMARY KEY (sura, aya));
CREATE TABLE IF NOT EXISTS tafsir_muyassar (
    sura INTEGER, aya INTEGER, text TEXT NOT NULL, footnotes TEXT, PRIMARY KEY (sura, aya));
CREATE TABLE IF NOT EXISTS hadith (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, text TEXT NOT NULL, explanation TEXT,
    hints_raw TEXT, words_meanings_raw TEXT, grade TEXT, attribution TEXT, reference TEXT,
    tarteeb INTEGER NOT NULL, version INTEGER NOT NULL, current INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, parent_id INTEGER NOT NULL,
    num INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS hadith_categories (
    hadith_id INTEGER NOT NULL, category_id INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS hadith_categories_by_hadith ON hadith_categories (hadith_id);
"""

_QURAN_TABLES = {
    Dataset.QURAN_UTHMANI: "quran_uthmani",
    Dataset.QURAN_SIMPLE: "quran_simple",
    Dataset.TAFSIR_MUYASSAR: "tafsir_muyassar",
}

_HADITH_COLUMNS = (
    "id",
    "title",
    "text",
    "explanation",
    "hints_raw",
    "words_meanings_raw",
    "grade",
    "attribution",
    "reference",
    "tarteeb",
    "version",
    "current",
)


class Store:
    """Safe to read from several threads: each thread gets its own connection.

    The connection of a thread that has ended is closed when another is opened, so a long-running
    server, which sees new threads on every question, does not collect them.
    """

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._connections: dict[threading.Thread, sqlite3.Connection] = {}
        self._lock = threading.Lock()
        self._db.executescript(_SCHEMA)

    @property
    def _db(self) -> sqlite3.Connection:
        if not hasattr(self._local, "db"):
            # Another thread touches a connection only to close it.
            db = sqlite3.connect(self._path, check_same_thread=False)
            db.row_factory = sqlite3.Row
            self._local.db = db
            with self._lock:
                for thread in [t for t in self._connections if not t.is_alive()]:
                    self._connections.pop(thread).close()
                self._connections[threading.current_thread()] = db
        return self._local.db

    def close(self) -> None:
        with self._lock:
            for db in self._connections.values():
                db.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # Writing. `with self._db` is one transaction: a failure rolls everything back.

    def write_quran(
        self,
        records: Sequence[UthmaniAyah] | Sequence[SimpleAyah] | Sequence[Tafsir],
        stamp: SourceStamp,
    ) -> None:
        table = _QURAN_TABLES[stamp.dataset]
        with self._db:
            self._db.execute(f"DELETE FROM {table}")
            for record in records:
                self._insert(table, record.model_dump())
            self._write_stamp(stamp)

    def write_hadith(self, data: HadithData, stamp: SourceStamp) -> None:
        with self._db:
            for table in ("hadith", "categories", "hadith_categories"):
                self._db.execute(f"DELETE FROM {table}")
            for category in data.categories:
                self._insert("categories", category.model_dump())
            for hadith in data.hadiths:
                self._insert("hadith", hadith.model_dump(include=set(_HADITH_COLUMNS)))
                for category_id in hadith.category_ids:
                    self._insert(
                        "hadith_categories", {"hadith_id": hadith.id, "category_id": category_id}
                    )
            self._write_stamp(stamp)

    def _insert(self, table: str, row: dict) -> None:
        columns = ", ".join(row)
        marks = ", ".join("?" * len(row))
        self._db.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})", tuple(row.values()))

    def _write_stamp(self, stamp: SourceStamp) -> None:
        self._db.execute("DELETE FROM stamps WHERE dataset = ?", (stamp.dataset,))
        self._insert("stamps", stamp.model_dump(mode="json"))

    # Reading.

    def get_stamp(self, dataset: Dataset) -> SourceStamp | None:
        row = self._db.execute("SELECT * FROM stamps WHERE dataset = ?", (dataset,)).fetchone()
        return SourceStamp(**{**row, "dataset": Dataset(row["dataset"])}) if row else None

    def quran_keys(self, dataset: Dataset) -> set[tuple[int, int]]:
        table = _QURAN_TABLES[dataset]
        return {(r["sura"], r["aya"]) for r in self._db.execute(f"SELECT sura, aya FROM {table}")}

    def get_ayah(self, sura: int, aya: int) -> Ayah | None:
        key = (sura, aya)
        uthmani = self._db.execute(
            "SELECT text FROM quran_uthmani WHERE sura = ? AND aya = ?", key
        ).fetchone()
        simple = self._db.execute(
            "SELECT text, matching_text FROM quran_simple WHERE sura = ? AND aya = ?", key
        ).fetchone()
        if not uthmani and not simple:
            return None
        return Ayah(
            sura=sura,
            aya=aya,
            uthmani=uthmani["text"] if uthmani else None,
            simple=simple["text"] if simple else None,
            matching_text=simple["matching_text"] if simple else None,
        )

    def iter_ayat(self) -> Iterator[Ayah]:
        rows = self._db.execute(
            "SELECT sura, aya FROM quran_uthmani UNION SELECT sura, aya FROM quran_simple "
            "ORDER BY sura, aya"
        ).fetchall()
        for row in rows:
            yield self.get_ayah(row["sura"], row["aya"])

    def get_tafsir(self, sura: int, aya: int) -> Tafsir | None:
        row = self._db.execute(
            "SELECT * FROM tafsir_muyassar WHERE sura = ? AND aya = ?", (sura, aya)
        ).fetchone()
        return Tafsir(**row) if row else None

    def iter_tafsir(self) -> Iterator[Tafsir]:
        for row in self._db.execute("SELECT * FROM tafsir_muyassar ORDER BY sura, aya"):
            yield Tafsir(**row)

    def get_hadith(self, hadith_id: int) -> Hadith | None:
        row = self._db.execute("SELECT * FROM hadith WHERE id = ?", (hadith_id,)).fetchone()
        return self._to_hadith(row) if row else None

    def iter_hadith(self) -> Iterator[Hadith]:
        for row in self._db.execute("SELECT * FROM hadith ORDER BY id"):
            yield self._to_hadith(row)

    def _to_hadith(self, row: sqlite3.Row) -> Hadith:
        links = self._db.execute(
            "SELECT category_id FROM hadith_categories WHERE hadith_id = ? ORDER BY rowid",
            (row["id"],),
        )
        return Hadith(
            **row,
            hints=_load(row["hints_raw"]),
            words_meanings=_load(row["words_meanings_raw"]),
            category_ids=[link["category_id"] for link in links],
        )

    def get_category(self, category_id: int) -> Category | None:
        row = self._db.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
        return Category(**row) if row else None

    def iter_categories(self) -> Iterator[Category]:
        for row in self._db.execute("SELECT * FROM categories ORDER BY id"):
            yield Category(**row)


def _load(raw: str | None) -> list | None:
    return json.loads(raw) if raw else None
