"""HadeethEnc Arabic SQLite file: hadith, categories and the links between them."""

import json
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from pydantic import ValidationError

from sanad_agentic_rag.ingest import open_read_only
from sanad_agentic_rag.models import Category, Hadith, HadithData


def parse(path: Path) -> HadithData:
    with closing(open_read_only(path)) as db:
        links: dict[int, list[int]] = defaultdict(list)
        for row in db.execute("SELECT hadeeth_id, category_id FROM category_hadeeth ORDER BY id"):
            links[row["hadeeth_id"]].append(row["category_id"])

        hadiths = [
            _hadith(row, links.get(row["id"], []))
            for row in db.execute("SELECT * FROM hadeeths ORDER BY id")
        ]
        categories = [
            Category(id=r["id"], title=r["title"], parent_id=r["parent_id"], num=r["num"])
            for r in db.execute("SELECT * FROM categories ORDER BY id")
        ]
    return HadithData(hadiths=hadiths, categories=categories)


def _hadith(row, category_ids: list[int]) -> Hadith:
    # The file's *_clean columns are deliberately not read.
    try:
        return Hadith(
            id=row["id"],
            title=row["title"],
            text=row["hadeeth"],
            explanation=row["explanation"],
            hints_raw=row["hints"],
            hints=_json(row["hints"]),
            words_meanings_raw=row["words_meanings"],
            words_meanings=_json(row["words_meanings"]),
            grade=row["grade"],
            attribution=row["attribution"],
            reference=row["reference"],
            tarteeb=row["tarteeb"],
            version=row["version"],
            current=row["current"],
            category_ids=category_ids,
        )
    except (json.JSONDecodeError, ValidationError) as error:
        raise ValueError(f"hadith {row['id']}: {error}") from error


def _json(raw: str | None):
    return json.loads(raw) if raw else None
