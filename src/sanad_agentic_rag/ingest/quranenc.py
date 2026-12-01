"""QuranEnc files: the Uthmani text (CSV) and the al-Muyassar tafsir (SQLite)."""

import csv
from contextlib import closing
from pathlib import Path

from sanad_agentic_rag.ingest import open_read_only
from sanad_agentic_rag.models import Tafsir, UthmaniAyah

_UTHMANI_HEADER = ["id", "sura", "aya", "uthmani"]


def parse_uthmani(path: Path) -> list[UthmaniAyah]:
    with open(path, encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != _UTHMANI_HEADER:
            raise ValueError(f"unexpected columns {reader.fieldnames}, want {_UTHMANI_HEADER}")
        return [
            UthmaniAyah(sura=row["sura"], aya=row["aya"], text=row["uthmani"]) for row in reader
        ]


def parse_muyassar(path: Path) -> list[Tafsir]:
    # The source column is called `translation`; its content is the Arabic tafsir.
    with closing(open_read_only(path)) as db:
        rows = db.execute("SELECT sura, aya, translation, footnotes FROM translations ORDER BY id")
        return [
            Tafsir(
                sura=row["sura"],
                aya=row["aya"],
                text=row["translation"],
                footnotes=row["footnotes"],
            )
            for row in rows
        ]
