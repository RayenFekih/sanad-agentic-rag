"""Small files in the real formats, filled with ordinary sentences. Never scripture or hadith."""

import csv
import sqlite3
from pathlib import Path

import pytest

from sanad_agentic_rag.ingest import validate
from sanad_agentic_rag.normalize import BASMALA

KEYS = [(1, 1), (2, 1), (2, 2)]
# Leading space, newline, diacritics, tatweel, no-break space: all must survive storage.
TEXTS = [
    " ذَهَبَ الوَلَدُ إِلَى المَدْرَسَةِ\u00a0صَبَاحًا ",
    "قَرَأَتْ أُخْتِي كِتَـــابًا\nجديدًا",
    "الجَوُّ جَمِيلٌ اليَوْمَ",
]


@pytest.fixture(autouse=True)
def small_quran(monkeypatch):
    monkeypatch.setattr(validate, "EXPECTED_AYAT", len(KEYS))
    monkeypatch.setattr(validate, "EXPECTED_SURAS", 2)


@pytest.fixture
def uthmani_file(tmp_path: Path):
    def make(keys=KEYS, texts=TEXTS) -> Path:
        path = tmp_path / "uthmani.csv"
        with open(path, "w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(["id", "sura", "aya", "uthmani"])
            for number, ((sura, aya), text) in enumerate(zip(keys, texts, strict=True), start=1):
                writer.writerow([number, sura, aya, text])
        return path

    return make


@pytest.fixture
def tanzil_file(tmp_path: Path):
    def make(texts=None, keys=KEYS) -> Path:
        # 2:1 carries the basmala, as the first ayah of a sura does in the real file.
        texts = texts or ["ذَهَبَ الوَلَدُ", f"{BASMALA} قَرَأَتْ أُخْتِي", "الجَوُّ جَمِيلٌ"]
        rows = ",\n".join(
            f"({n}, {s}, {a}, '{t}')"
            for n, ((s, a), t) in enumerate(zip(keys, texts, strict=True), start=1)
        )
        path = tmp_path / "simple.sql"
        path.write_text(
            "-- dump\n\n"
            "#====\n#  Tanzil Quran Text (Simple Minimal, Version 9.9)\n"
            "#  Test notice\n#====\n\n"
            f"INSERT INTO `quran_text` (`index`, `sura`, `aya`, `text`) VALUES\n{rows};\n",
            encoding="utf-8",
        )
        return path

    return make


@pytest.fixture
def muyassar_file(tmp_path: Path):
    def make(keys=KEYS, texts=TEXTS) -> Path:
        path = tmp_path / "tafsir.sqlite"
        path.unlink(missing_ok=True)
        db = sqlite3.connect(path)
        db.execute(
            "CREATE TABLE translations (id INTEGER PRIMARY KEY, sura INTEGER, aya INTEGER,"
            " translation TEXT, footnotes TEXT)"
        )
        db.executemany(
            "INSERT INTO translations (sura, aya, translation, footnotes) VALUES (?, ?, ?, '')",
            [(s, a, t) for (s, a), t in zip(keys, texts, strict=True)],
        )
        db.commit()
        db.close()
        return path

    return make


def hadith_row(hadith_id: int, **changes) -> dict:
    row = {
        "id": hadith_id,
        "title": "عنوان",
        "hadeeth": TEXTS[0],
        "explanation": "شرح قصير",
        "hints": '["فائدة أولى", "فائدة ثانية"]',
        "words_meanings": '[{"word": "المدرسة", "meaning": "مكان التعلم"}]',
        "grade": "درجة تجريبية",
        "attribution": "مصدر تجريبي",
        "reference": "مرجع",
        "tarteeb": 10,
        "version": 2,
        "current": 1,
    }
    return row | changes


@pytest.fixture
def hadith_file(tmp_path: Path):
    def make(rows=None) -> Path:
        rows = rows if rows is not None else [hadith_row(1)]
        path = tmp_path / "hadith.sqlite"
        path.unlink(missing_ok=True)
        db = sqlite3.connect(path)
        columns = list(hadith_row(0))
        db.execute(f"CREATE TABLE hadeeths ({', '.join(columns)})")
        db.execute("CREATE TABLE categories (id, title, num, parent_id)")
        db.execute(
            "CREATE TABLE category_hadeeth (id INTEGER PRIMARY KEY, category_id, hadeeth_id)"
        )
        db.executemany(
            f"INSERT INTO hadeeths VALUES ({', '.join('?' * len(columns))})",
            [tuple(row[c] for c in columns) for row in rows],
        )
        db.execute("INSERT INTO categories VALUES (7, 'تصنيف', 1, 0)")
        db.execute("INSERT INTO category_hadeeth (category_id, hadeeth_id) VALUES (7, 1)")
        db.commit()
        db.close()
        return path

    return make
